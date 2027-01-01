"""Two channels in the owner's own server. copilot-log gets every new replay, a ping when one fails, and what's new in
Replay Copilot. 6mans-log gets what's new on the site itself. Write releases in copilot.md and sixmans.md: each heading is posted once.

A game someone kept to themselves, or only shares by link, is counted there without saying whose it is.
"""
import asyncio
import logging
import os
import re
import time
from pathlib import Path

import discord

from .looks import INFO

log = logging.getLogger("inhouse.copilot")
NEWS = {"copilotlog": Path(__file__).parent / "copilot.md", "6manslog": Path(__file__).parent / "sixmans.md"}  # by channel name
EVERY = 15        # seconds between posts, so a big batch is a few messages and not a hundred
SETTLE = 6        # seconds after the last replay, so its ballchasing link can still join it
PINGS = 600       # seconds between pings. Failures in between are still listed
FAST, GROUP = 5, 600  # more than 5 in ten minutes: one post every ten minutes, until it calms down
RED = 0xE5484D
MAYOR = int(os.environ.get("PING_USER_ID") or 0)  # the Discord user a failure pings. Nobody when it isn't set
safe = lambda text: discord.utils.escape_markdown(" ".join(str(text).split())[:120])


def releases(text):
    """(heading, body) of each release on the page, oldest first."""
    parts = re.split(r"^## ", text, flags=re.M)[1:]
    return [(h.strip(), body.strip()) for h, _, body in (p.partition("\n") for p in reversed(parts))]


class CopilotLog:
    def __init__(self, server, clock=time.monotonic):
        self.server, self.clock = server, clock
        self.good, self.bad, self.hidden, self.pinged = [], [], 0, -PINGS
        self.times, self.posted = {"good": [], "bad": []}, {"good": -GROUP, "bad": -GROUP}
        self.where = {}  # which waiting line is about which replay

    def channel(self, name="copilotlog"):
        guild = self.server.guild
        return next((c for c in guild.text_channels if re.sub(r"[^a-z0-9]", "", c.name.lower()) == name), None) if guild else None

    # ---------- what happened. These only take notes, so an upload never waits for Discord ----------
    def _seen(self, kind):
        self.times[kind] = [*self.times[kind], self.clock()][-FAST - 1:]

    def _due(self, kind):
        """A few are posted as they come. When they come in fast, they wait for one post every ten minutes."""
        now, times = self.clock(), self.times[kind]
        return len(times) <= FAST or now - times[0] >= GROUP or now - self.posted[kind] >= GROUP

    def added(self, who, what, page="", guid=""):
        self._seen("good")
        link = page and self.server.link(page)
        self.good.append(f"**{safe(who)}** added {safe(what)}" + (f": [6mans.com]({link})" if link else ""))
        if guid:
            self.where[who, guid.upper()] = len(self.good) - 1

    def linked(self, who, guid, url):
        """The same replay is on ballchasing too. Too late once it's posted."""
        n = self.where.pop((who, guid.upper()), None)
        if n is not None:
            self.good[n] += f", [ballchasing]({url})"

    def added_hidden(self):
        self._seen("good")
        self.hidden += 1

    def failed(self, why, who=""):
        self._seen("bad")
        self.bad.append(f"**{safe(who)}:** {safe(why)}" if who else safe(why))

    # ---------- posting ----------
    async def flush(self, all=False):
        """Post what is due. all: everything, such as before a restart."""
        good, bad, hidden = [], [], 0
        if (self.good or self.hidden) and (all or self._due("good")):
            good, hidden, self.good, self.hidden = self.good, self.hidden, [], 0
            self.where = {}
            self.posted["good"] = self.clock()
        if self.bad and (all or self._due("bad")):
            bad, self.bad = self.bad, []
            self.posted["bad"] = self.clock()
        channel = (good or bad or hidden) and self.channel()
        if not channel:
            return 0
        count = len(good) + hidden
        if hidden:
            good.append(f"{hidden} private or unlisted {'game was' if hidden == 1 else 'games were'} added")
        try:
            if good:
                await channel.send(embed=self._list("New replay" if count == 1 else f"{count} new replays", good, INFO), silent=True, allowed_mentions=discord.AllowedMentions.none())
            if bad:
                ping = bool(MAYOR) and self.clock() - self.pinged >= PINGS
                await channel.send(f"<@{MAYOR}>" if ping else None, embed=self._list("A replay failed" if len(bad) == 1 else f"{len(bad)} replays failed", bad, RED),
                                   allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=[discord.Object(MAYOR)] if ping else False))
                if ping:
                    self.pinged = self.clock()
        except discord.HTTPException as e:
            log.warning("Couldn't post in #%s: %s", channel.name, e)
            return 0
        return len(good) + len(bad)

    @staticmethod
    def _list(title, lines, color):
        shown, size = [], 0
        for n, line in enumerate(lines):
            if size + len(line) > 3800:  # Discord takes 4096 characters
                shown.append(f"and {len(lines) - n} more")
                break
            shown.append(line)
            size += len(line) + 1
        return discord.Embed(title=title, description="\n".join(shown), color=color)

    async def post_news(self, texts=None):
        """Post each release that hasn't been posted, in its channel. Returns how many."""
        return sum([await self._post(name, text) for name, text in (texts or {n: f.read_text(encoding="utf-8") for n, f in NEWS.items()}).items()])

    async def _post(self, name, text):
        server, key = self.server, f"{name}_told"
        told, sent = server.engine.get_meta(key, []), 0
        fresh = [r for r in releases(text) if r[0] not in told]
        if not fresh or not server.link("/"):  # never from someone's own computer
            return 0
        channel = self.channel(name)
        if not channel:
            log.warning("There's no %s channel the bot can see, so what's new wasn't posted.", name)
            return 0
        for heading, body in fresh:
            body = re.sub(r"\]\((/[^)]*)\)", lambda m: f"]({server.link(m[1])})", body)
            server.engine.set_meta(key, [*told, heading])  # first, so it's never posted twice
            try:
                await channel.send(embed=discord.Embed(title=heading, description=body[:4096], color=INFO), allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException as e:
                server.engine.set_meta(key, told)
                log.warning("Couldn't post what's new in #%s: %s", channel.name, e)
                return sent
            told = [*told, heading]
            sent += 1
        log.info("Posted %s releases in #%s.", sent, channel.name)
        return sent

    async def run(self):
        while True:
            await asyncio.sleep(EVERY)
            try:
                while self.times["good"] and self.clock() - self.times["good"][-1] < SETTLE:
                    await asyncio.sleep(1)
                await self.flush()
            except Exception:
                log.exception("The copilot-log post failed")
