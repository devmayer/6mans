"""Slow, unhurried work on server members: automatic roles, MMR in names and profile pictures. Mixed into Server.

It has its own worker so that a pile of name changes never holds up a match.
"""
import asyncio
import logging
import time

import discord

from .dummies import is_test_id

log = logging.getLogger("inhouse.members")
PICTURES = 20  # profile pictures looked up per minute


def real_name(engine, member):
    """Someone's name without the MMR the bot added."""
    if engine.nickname(member.id):
        nick = getattr(member, "nick", None)
        if engine.is_tagged(member.id, nick):
            return engine.nickname(member.id)["original"] or member.global_name or member.name
    return member.display_name


class Members:
    def _start_members(self):
        self.slow: dict[tuple, None] = {}
        self.slow_wake = asyncio.Event()
        self.away: dict[str, float] = {}  # people who aren't in the server, and when to look again
        self.slow_jobs = {"autoroles": lambda _: self._sync_autoroles(), "nick": self._sync_nick,
                          "picture": self._sync_picture}

    def later(self, kind, ident=0):
        self.slow[(kind, ident)] = None
        self.slow_wake.set()

    async def _slow_worker(self):
        await self.wait_until_ready()
        while True:
            await self.slow_wake.wait()
            self.slow_wake.clear()
            while self.slow:
                kind, ident = next(iter(self.slow))
                del self.slow[(kind, ident)]
                try:
                    if self.guild:
                        await self.slow_jobs[kind](ident)
                except discord.Forbidden as error:
                    log.warning("Missing a permission for %s %s: %s", kind, ident, error)
                except Exception:
                    log.exception("couldn't do %s %s", kind, ident)

    async def _minutes(self):
        await self.wait_until_ready()
        while True:
            try:
                self.later("autoroles")  # bans run out without anything else happening
                for uid in self.engine.old_pictures(PICTURES):
                    self.later("picture", uid)
            except Exception:
                log.exception("the minute's work failed")
            await asyncio.sleep(60)

    async def _present(self, uid):
        """A server member, or None. People who left are only looked up again after an hour."""
        if is_test_id(uid) or self.away.get(uid, 0) > time.monotonic():
            return None
        found = await self._lookup([{"id": uid}])
        if not found:
            self.away[uid] = time.monotonic() + 3600
        return found[0] if found else None

    async def _sync_autoroles(self):
        want, have, stuck = self.engine.wanted_roles(), self.engine.role_holders(), set()
        for role_id, uid in sorted(have - want) + sorted(want - have):
            if role_id in stuck:
                continue
            role, give = self.guild.get_role(int(role_id)), (role_id, uid) in want
            if not role:
                if not give:
                    self.engine.hold_role(role_id, uid, False)
                continue
            member = await self._present(uid)
            try:
                if member:
                    await (member.add_roles if give else member.remove_roles)(role, reason="Automatic role")
            except discord.NotFound:
                continue
            except discord.Forbidden:
                stuck.add(role_id)
                log.warning("Can't manage the role %s. The bot needs Manage Roles, and its own role above that one.", role.name)
                continue
            if member or not give:
                self.engine.hold_role(role_id, uid, give)

    async def _sync_nick(self, uid):
        row, tag = self.engine.nickname(uid), self.engine.name_tag(uid)
        if not row and not tag or str(uid) == str(self.guild.owner_id):  # Discord doesn't let bots rename the owner
            return
        member = await self._present(str(uid))
        if not member:
            return
        ours = self.engine.is_tagged(uid, member.nick)
        original = row["original"] if ours else member.nick
        try:
            if not tag:
                if ours:
                    await member.edit(nick=original, reason="MMR in names is off")
                self.engine.save_nickname(uid, None, None)
                return
            name = real_name(self.engine, member)[:31 - len(tag)].strip()
            shown = f"{tag} {name}" if self.engine.get_meta("nick")["front"] else f"{name} {tag}"
            if member.nick != shown:
                # Saved first, so a restart in between can't mistake the new name for one they chose.
                self.engine.save_nickname(uid, original, shown)
                await member.edit(nick=shown, reason="MMR in names")
            elif not ours:
                self.engine.save_nickname(uid, None if not row else row["original"], shown)
        except discord.Forbidden:
            log.info("Can't rename %s: they rank above the bot, or it lacks Manage Nicknames.", uid)

    async def _sync_picture(self, uid):
        """Profile pictures for people who haven't used this bot yet, such as those from the old one."""
        if is_test_id(uid) or not uid.isdigit():
            return self.engine.set_picture(uid, None)
        person = await self._present(uid)
        if not person:
            try:
                person = await self.fetch_user(int(uid))
            except discord.NotFound:
                pass
        self.engine.set_picture(uid, person.display_avatar.with_size(128).url if person else None)
