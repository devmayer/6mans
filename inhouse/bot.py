"""Discord side: shows the engine's state in channels and turns clicks into engine calls.

Bot is the one connection to Discord. It keeps a Server for each Discord server it's in, with its own
database, and passes each event to the right one.

Engine changes mark a queue or match as dirty; one worker then brings Discord
in line with the database. Because it works from saved state, a restart simply
picks up where it left off.
"""
import asyncio
import io
import json
import logging
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import discord
from discord import app_commands

from . import medals, news, nudge, transcript
from .backup import Backups
from .dummies import TEST_IDS, Dummies, is_test_id
from .corrections import REPLAY_WINDOW
from .engine import ACTIVE, SUB_WAIT, TEAMS, TIE, Engine, QueueError, read_result
from .extras import Extras, close_at
from .here import HERE, Current, Unsure
from .insights import climb_text
from .looks import ACT, EMOJI, INFO, LIVE, OFF, badge, bar, icon, pictures, trend
from .members import Members, real_name
from .screenshots import Screenshots
from .staff_commands import add_staff_commands

log = logging.getLogger("inhouse.bot")
BOARD_PAGE = 15  # players on each page of the leaderboard
SUB_PING_AFTER = 60  # seconds a dodger has to come back before anyone is pinged for a sub
PING_EVERY = 900  # seconds between pings for more players in the same queue
PING_STAYS = 1800  # seconds before a ping for players or a sub is deleted
NO_PINGS = discord.AllowedMentions.none()
TEAM_DOTS = {0: "🔵", 1: "🟠"}
TEAM_COLORS = {0: 0x4DB2FF, 1: 0xFF9F43}
# Discord has blue, green, red and gray buttons. Blue Team gets the blue one, and Orange Team stands out by its dot.
TEAM_STYLES = {0: discord.ButtonStyle.primary, 1: discord.ButtonStyle.secondary}
VOTE_LOOKS = {"captains": (discord.ButtonStyle.primary, "👑"), "random": (discord.ButtonStyle.success, "🎲"),
              "off": (discord.ButtonStyle.secondary, "🚫")}
MAPS = {"none": "not used", "random": "picked at random", "vote": "players vote"}
RANK_ICONS = Path(__file__).parent / "static" / "ranks"
STATUS_EVERY = 6  # seconds
ROTATE_EVERY = 20  # seconds each status line stays up
SINK_AFTER = 3  # seconds between something being posted and the queue panel moving beneath it
VOTES = {"team": {"captains": "Captains", "random": "Random teams"}, "mmr": {"off": "Disable MMR"}}
METHODS = {"balanced": "Balanced", "random": "Random", "captains": "Captains"}
# What the bot asks for when it's added to a server
PERMISSIONS = discord.Permissions(
    manage_channels=True, manage_roles=True, manage_nicknames=True, move_members=True, connect=True, view_channel=True,
    send_messages=True, embed_links=True, add_reactions=True, read_message_history=True)
NEEDED = {"manage_channels": "Manage Channels", "manage_roles": "Manage Roles", "move_members": "Move Members"}
NEEDED_HERE = {"view_channel": "View Channel", "send_messages": "Send Messages", "embed_links": "Embed Links",
               "read_message_history": "Read Message History"}


def esc(text):
    return discord.utils.escape_markdown(text)


def tag(p):
    """A mention, or just the name for a test player Discord doesn't know."""
    return f"**{esc(p['name'])}**" if is_test_id(p["id"]) else f"<@{p['id']}>"


def named(p):
    """A player inside an embed. Phones show a mention there as a bare ID number unless they happen to know the person."""
    return f"**{esc(p['name'])}**"


RANK_EMOJI = {}  # rank icon name -> how to write it in a message, filled in once Discord has the pictures


def rank_text(p, icon=True):
    if p["rank"]:
        return icon and RANK_EMOJI.get(p["rank"]["icon"]) or p["rank"]["name"]  # the picture is the letter
    return f"placing {p['placement'][0]}/{p['placement'][1]}"


def rank_mark(p):
    """The rank picture to put before a name, or nothing while there isn't one."""
    found = p.get("rank") and RANK_EMOJI.get(p["rank"]["icon"])
    return f"{found} " if found else ""


def button(label, custom_id, style=discord.ButtonStyle.secondary, disabled=False, emoji=None, row=None):
    return discord.ui.Button(label=label[:80], custom_id=custom_id, style=style, disabled=disabled, emoji=emoji, row=row)


def result_label(choice):
    winner = read_result(choice)
    return "Tie" if winner == TIE else f"{TEAMS[winner]} won"


def url_button(label, url, emoji=None, row=None):
    return discord.ui.Button(label=label, url=url, emoji=emoji, row=row)


def duration(seconds):
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
        if seconds >= size and seconds % size == 0:
            n = seconds // size
            return f"{n} {unit}{'' if n == 1 else 's'}"
    return "0 seconds"


def soon(timestamp):
    """A countdown that Discord keeps up to date, like "in 5 minutes"."""
    return f"<t:{int(timestamp)}:R>"


def at(timestamp):
    return datetime.fromtimestamp(timestamp, UTC)


def day_text(day):
    """How much someone moved in the last 24 hours, or nothing if they haven't played."""
    if not day["points"]:
        return ""
    return f" · {trend(day['change'])} {day['change']:+d}"


def team_lines(m, team):
    lines = []
    for p in (p for p in m["players"] if p["team"] == team):
        crown = f"{icon('crown')} **Captain** " if p["id"] in m["captains"] and m["phase"] != "done" else ""
        change = f" ({p['delta']:+d})" if p["delta"] is not None else ""
        star = f" {icon('mvp')}" if p["id"] == m["mvp"] else ""
        ign = f" · {esc(p['ign'])}" if p["ign"] and p["after"] is None else ""
        lines.append(f"{crown}{named(p)}{ign} {p['mmr'] if p['after'] is None else p['after']}{change}{star}")
    return "\n".join(lines) or "Nobody yet"


class Server(Members, Screenshots, Extras, Backups):
    """One Discord server: its database, and everything the bot shows there."""

    def __init__(self, client, engine, guild_id):
        self.client, self.engine, self.guild_id, self.settings = client, engine, guild_id, client.settings
        self.home = guild_id == self.settings.guild_id  # the bot owner's own server
        self.fetch_user, self.wait_until_ready = client.fetch_user, client.wait_until_ready
        self.dirty: dict[tuple, None] = {}
        self.wake = asyncio.Event()
        self.members: dict[str, tuple] = {}
        self.dummies = Dummies(engine)
        self.phases: dict[int, str] = {}  # what the log last said about each match
        self.jobs: set[asyncio.Task] = set()
        self.sync = {"queue": self._sync_queue, "match": self._sync_match, "user": self._sync_roles,
                     "panel": self._drop_panel, "repost": lambda qid: self._sync_queue(qid, repost=True),
                     "dodge": self._warn_dodger, "season": self._post_season, "still": self._ask_still}
        self.lineup: dict[int, tuple] = {}  # each queue's last shown players and its joined/left line
        self.pinged: dict[int, float] = {}  # when each queue last asked for more players
        self.pings = engine.get_meta("pings", [])  # [channel, message, when to delete it], saved so a restart doesn't forget
        self.clearing, self.recap_look = None, 0
        self.closing: set[int] = set()
        self.nudge_at, self.nudging = engine.clock() + 60, None  # when to next look for members who haven't verified
        self.due: dict[int, float] = {}  # matches about to ask for a sub, and when
        self.sinking: dict[int, bool] = {}  # channels about to have their queue panels moved to the bottom
        self.shown: dict[int, str] = {}  # what each match panel last showed, to skip pointless edits
        self._start_members()
        self._start_screenshots()
        engine.listeners.append(self._changed)

    def start(self):
        for job in (self._worker(), self._slow_worker(), self._minutes()):
            self._spawn(job)

    async def stop(self):
        jobs = list(self.jobs)
        for job in jobs:
            job.cancel()
        await asyncio.gather(*jobs, return_exceptions=True)
        self.engine.db.close()

    def tick(self):
        self.engine.tick()
        self.dummies.step()
        for mid, when in list(self.due.items()):
            if self.engine.clock() >= when:
                del self.due[mid]
                self._changed("match", mid)
        if self.guild and not (self.clearing and not self.clearing.done()) and any(self.engine.clock() >= x[2] for x in self.pings):
            self.clearing = self._spawn(self._clear_pings())
        self.recap_tick()
        self.backup_tick()
        if self.engine.clock() >= self.nudge_at and not (self.nudging and not self.nudging.done()):
            self.nudge_at = self.engine.clock() + nudge.LOOK
            if self.engine.get_meta("verify"):
                self.nudging = self._spawn(nudge.remind(self))

    @property
    def tree(self):
        return self.client.tree

    @property
    def latency(self):
        return self.client.latency

    @property
    def user(self):
        return self.client.user

    async def check_roles(self, qid, uid):
        """Stop someone joining a queue that needs a role they, or someone in their party, don't have."""
        row = self.engine._one("SELECT name, config FROM queues WHERE id=? AND archived=0", qid)
        need = set(json.loads(row["config"])["required_roles"]) if row else None
        if not need:
            return
        solo = json.loads(row["config"])["team_size"] == 1
        for who in {str(uid)} if solo else {str(uid), *self.engine.party(uid)}:
            if is_test_id(who):
                continue
            found = await self._lookup([{"id": who}])
            if not found or not need & {str(r.id) for r in found[0].roles}:
                names = " or ".join(f"**{r.name}**" for x in need if (r := self.guild.get_role(int(x)))) or "a role that was deleted"
                raise QueueError(f"{'You need' if who == str(uid) else self.engine.user_view(who)['name'] + ' needs'} {names} "
                                 f"to join {row['name']}.")

    def link(self, path=""):
        """A portal address Discord will accept in a message, or None while it's only on this computer."""
        host = urlparse(self.settings.public_url).hostname or ""
        page = path if self.home else f"/s/{self.guild_id}{path}"
        return None if "." not in host or host.startswith("127.") else self.settings.public_url + page

    @property
    def rank_emoji(self):
        return RANK_EMOJI

    # ---------- bridge used by the portal ----------
    @property
    def guild(self):
        return self.client.get_guild(self.guild_id)

    @property
    def staff_roles(self):
        """Roles chosen with /staffrole. The owner's own server starts with the ones in its settings."""
        chosen = self.engine.get_meta("staff_roles")
        return chosen if chosen is not None else self.settings.staff_roles if self.home else []

    def is_staff(self, member):
        return member.guild_permissions.manage_channels or any(r.id in self.staff_roles for r in member.roles)

    def missing(self, channel):
        """Names of the permissions the bot lacks for running a queue in this channel."""
        me = self.guild.me
        here = channel.permissions_for(me)
        return [name for have, need in ((me.guild_permissions, NEEDED), (here, NEEDED_HERE))
                for key, name in need.items() if not getattr(have, key)]

    def about(self):
        """What the website shows about this server."""
        g = self.guild
        return {"id": str(self.guild_id), "name": g.name if g else "", "home": self.home,
                "icon": g.icon.with_size(128).url if g and g.icon else "", "members": g.member_count if g else 0}

    async def toggle_role(self, member, key):
        """Someone pressed a button from /pingroles, or from the older get-roles message."""
        rid = int(key) if key.isdigit() and int(key) in self.engine.get_meta("pingroles", []) else \
            self.engine.get_meta("layout", {}).get(f"{key}:role", 0)
        role = self.guild.get_role(rid)
        if not role:
            return "That role isn't on offer any more."
        if medals.staff_powers(self.guild, role):
            return "That role has staff permissions now, so I can't hand it out."
        if any(r.id == role.id for r in member.roles):
            await member.remove_roles(role, reason="Chose fewer queue pings")
            return f"Removed. You won't be pinged for **{esc(medals.pings_for(self, role))}** any more."
        await member.add_roles(role, reason="Chose queue pings")
        return f"You now have pings for **{esc(medals.pings_for(self, role))}**."

    async def member(self, uid):
        """Current server member, or None. Remembered for a minute. Unsure if Discord can't say yet."""
        uid = str(uid)
        cached = self.members.get(uid)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        if not uid.isdigit():
            return None
        if not self.guild:  # the website starts before the bot has its server. "Not a member" would make every app think it was disconnected
            raise Unsure
        try:
            m = await self.guild.fetch_member(int(uid))
            info = {"name": real_name(self.engine, m), "avatar": m.display_avatar.with_size(128).url, "staff": self.is_staff(m),
                    "roles": [str(r.id) for r in m.roles]}
        except discord.NotFound:
            info = None
        except discord.HTTPException as error:
            if not cached:
                raise Unsure from error
            return cached[1]
        self.members[uid] = (time.monotonic() + 60, info)
        return info

    def channels(self):
        return [{"id": str(c.id), "name": c.name} for c in self.guild.text_channels] if self.guild else []

    def voice_channels(self):
        return [{"id": str(c.id), "name": c.name} for c in self.guild.voice_channels] if self.guild else []

    def roles(self):
        return [{"id": str(r.id), "name": r.name} for r in self.guild.roles
                if not r.is_default() and not r.managed] if self.guild else []

    # ---------- lifecycle ----------
    async def ready(self):
        """Connected: bring everything in this server up to date."""
        try:
            await medals.refresh(self)
        except (discord.HTTPException, QueueError, KeyError) as error:
            log.warning("Couldn't update the role buttons: %s", error)
        for q in self.engine.queues():
            self._changed("queue", q["id"])
            if q["channel_id"]:
                self.sink(int(q["channel_id"]))  # in case people talked while the bot was off
        for mid in self.engine.open_matches():
            self._changed("match", mid)
        if not self.engine.get_meta("result_buttons", 0):  # once: results posted before there was a Revert button
            for r in self.engine._all("SELECT id, discord FROM matches WHERE phase='done' AND closed=1 ORDER BY id DESC LIMIT 25"):
                if json.loads(r["discord"]).get("result"):
                    self._changed("match", r["id"])
            self._changed("ranks", 0)  # their MMR may have been worked out again too
            self.engine.set_meta("result_buttons", 1)

    async def welcome(self):
        """Just added: say how to get going, somewhere people will see it."""
        g = self.guild
        channel = next((c for c in (g.system_channel, *g.text_channels) if c and not {"View Channel", "Send Messages", "Embed Links"}
                        & set(self.missing(c))), None)
        if not channel:
            return
        embed = discord.Embed(title="Thanks for adding me!", color=INFO, description="\n".join([
            "**To set up your first queue** (anyone with Manage Channels can):",
            "1. Go to the channel people should queue in.",
            "2. Run `/setup`. Give the queue a name, a team size and a voice channel to meet in.",
            "3. That's it. Try it alone with `/testfill`, then `/testclear`.",
            "", "**Then, if you like**",
            "`/staffrole add` lets a role run queues. `/adminping` picks who settles matches nobody voted on.",
            "`/settings` changes a queue, like its ping role. `/pingroles` posts buttons for people to pick those roles up.",
            "`/help` lists everything."]))
        view = discord.ui.View(timeout=None)
        if self.link():
            view.add_item(url_button("Your server's page", self.link(), emoji="🌐"))
            view.add_item(url_button("Setup guide", self.settings.public_url + "/docs/setup", emoji="📖"))
        await channel.send(embed=embed, view=view)

    def _spawn(self, coro):
        task = asyncio.create_task(coro)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
        return task

    def _changed(self, kind, ident):
        if kind == "autoroles":
            return self.later("autoroles")
        if kind in ("queue", "match", "user") and self.engine.auto_roles():
            self.later("autoroles")
        if kind == "user" and (self.engine.get_meta("nick") or self.engine.nickname(ident)):
            self.later("nick", str(ident))
        if kind not in self.sync and kind != "ranks":
            return
        self.dirty[(kind, ident)] = None
        if kind in ("queue", "match"):
            self.client.news.set()
        self.wake.set()

    async def _worker(self):
        await self.wait_until_ready()
        while True:
            await self.wake.wait()
            self.wake.clear()
            while self.dirty:
                kind, ident = next(iter(self.dirty))
                del self.dirty[(kind, ident)]
                if kind == "ranks":
                    for row in self.engine._all("SELECT DISTINCT user_id FROM ratings"):
                        self._changed("user", row["user_id"])
                    continue
                try:
                    if self.guild:
                        await self.sync[kind](ident)
                except discord.Forbidden as exc:
                    log.warning("Missing a Discord permission while updating %s %s: %s", kind, ident, exc)
                except Exception:
                    log.exception("couldn't update %s %s", kind, ident)

    # ---------- dodge warnings ----------
    async def _warn_dodger(self, details):
        mid, uid, count, limit, ban = map(int, details.split(":"))
        name = esc(self.engine.match_view(self.engine.match(mid))["queue"])
        text = f"You didn't ready up for match #{mid} in **{name}**. "
        if count >= limit:
            text += f"That's {count} in a week, so you can't queue for {duration(ban)}. You can again {soon(self.engine.user(uid)['banned_until'])}."
        else:
            text = (f"{icon('warn')} **Warning:** {text}That's {count} of {limit}. "
                    f"Reach {limit} within a week and you'll be banned from queueing for {duration(ban)}.")
        text += self._way_back(mid, uid)
        for member in await self._lookup([{"id": uid}]):
            try:
                await member.send(text)
            except discord.Forbidden:
                log.info("Couldn't DM %s about dodging: they don't accept DMs from the server.", uid)

    def _way_back(self, mid, uid):
        """How to undo an accidental dodge, while that's still possible."""
        m = self.engine.match(mid)
        if not self.engine.spot_kept(m, uid):
            return ""
        return (f"\n\n**Didn't mean to?** Press **Join Queue** in <#{self.engine.queue(m['queue_id'])['channel_id']}> to take your "
                f"spot back, and it won't count as a dodge. The spot is open until a sub takes it, or {soon(m['deadline'])}.")

    # ---------- queue panel ----------
    async def message(self, message):
        if not message.author.bot or message.author.id == self.user.id:  # two bots doing this would never stop
            self.sink(message.channel.id)
        if not message.author.bot and message.guild:
            await self._files_posted(message)

    def _panels(self, channel_id):
        """{queue id: panel message id} for the queues whose join panel is in this channel."""
        return {r["id"]: int(r["message_id"] or 0) for r in self.engine._all(
            "SELECT id, message_id FROM queues WHERE channel_id=? AND archived=0", str(channel_id))}

    def sink(self, channel_id, always=False):
        """Soon, put the channel's queue panels back at the bottom. A burst of messages counts once."""
        if channel_id in self.sinking:
            self.sinking[channel_id] |= always
        elif self._panels(channel_id):
            self.sinking[channel_id] = always
            self._spawn(self._sink(channel_id))

    async def _sink(self, channel_id):
        await asyncio.sleep(SINK_AFTER)
        always, panels = self.sinking.pop(channel_id), self._panels(channel_id)
        channel = self._channel(channel_id)
        if channel and (always or channel.last_message_id not in panels.values()):
            for qid in panels:
                self._changed("repost", qid)

    def _channel(self, cid):
        return self.guild.get_channel(int(cid)) if cid else None

    async def _drop_panel(self, where):
        """Delete the panel a queue left behind when it moved to another channel."""
        channel_id, message_id = where.split("/")
        channel = self._channel(channel_id)
        if channel:
            try:
                await channel.get_partial_message(int(message_id)).delete()
            except discord.NotFound:
                pass

    async def _sync_queue(self, qid, repost=False):
        row = self.engine._one("SELECT * FROM queues WHERE id=?", qid)
        channel = self._channel(row["channel_id"])
        if not channel:
            return
        old = channel.get_partial_message(int(row["message_id"])) if row["message_id"] else None
        if old and (row["archived"] or repost):
            try:
                await old.delete()
            except discord.NotFound:
                pass
            old = None
        if row["archived"]:
            return
        q = self.engine.queue_view(row)
        locked = q["config"]["locked"]
        grew = len(q["players"]) > len(self.lineup.get(qid, (q["players"],))[0])
        news = self._queue_news(qid, [p["id"] for p in q["players"]])
        players_waiting = bool(q["players"])
        players = "\n".join(f"{rank_mark(p)}{named(p)}" for p in q["players"]) or "Nobody's in yet. Press **Join Queue** to start one."
        left = q["size"] - len(q["players"])
        name = q["name"] if q["name"].lower().endswith("queue") else q["name"] + " Queue"
        embed = discord.Embed(title=name, timestamp=at(row["changed_at"]),
                              color=OFF if locked else ACT if players_waiting and left <= close_at(q["size"]) else INFO,
                              description=(f"{icon('lock')} **Locked by staff.** Nobody can join right now.\n\n" if locked else "")
                              + f"{news}**Queue {len(q['players'])}/{q['size']}** {bar(len(q['players']), q['size'])}\n{players}"
                              + (f"\n\n{self._timer_line(q)}" if players_waiting else ""))
        embed.set_thumbnail(url=badge(self.link, q["size"] // 2))
        view = discord.ui.View(timeout=None)
        view.add_item(button("Join Queue", f"iq:join:{qid}", discord.ButtonStyle.success, disabled=locked, emoji="🎮", row=0))
        view.add_item(button("Leave Queue", f"iq:leave:{qid}", discord.ButtonStyle.danger, emoji="🚪", row=0))
        if q["check"] and q["check"]["waiting"]:
            view.add_item(button("Keep My Spot", f"iq:stay:{qid}", discord.ButtonStyle.primary, emoji="✋", row=1))
        if q["config"]["ping_role_id"]:
            view.add_item(button("Ping for Players", f"iq:ping:{qid}", emoji="📣", disabled=locked, row=0))
        view.add_item(button("Almost Full Alert", f"iq:alert:{qid}", emoji="🔔", disabled=locked, row=0))
        view.add_item(button("My Stats", f"iq:mine:{qid}", discord.ButtonStyle.primary, emoji="📊", row=1))
        if self.link():
            view.add_item(url_button("Leaderboard", self.link(f"/leaderboard/{qid}"), emoji="🏆", row=1))
            view.add_item(url_button("Web Queue", self.link(), emoji="🌐", row=1))
        else:
            view.add_item(button("Leaderboard", f"iq:board:{qid}", emoji="🏆", row=1))
        self.alert_people(q)
        shown = False
        if old:
            try:
                await old.edit(embed=embed, view=view)
                shown = True
            except discord.NotFound:
                pass
        if not shown:
            message = await channel.send(embed=embed, view=view, silent=True)
            self.engine.set_queue_message(qid, message.id)
        if grew and q["config"]["ping_role_id"] and 0 < q["size"] - len(q["players"]) <= q["config"]["ping_left"]:
            text = self.need(q)
            if text:
                await self._send_ping(q["config"], channel, **text)

    async def _send_ping(self, cfg, home, **message):
        """Post in the queue's ping channel, or its join channel if there isn't one. Returns the channel and message."""
        channel, sent = self._channel(cfg["ping_channel_id"]), None
        if channel:
            try:
                sent = await channel.send(**message)
            except discord.Forbidden:
                log.warning("I'm not allowed to post in #%s, so I'm pinging in the queue's channel.", channel.name)
        if not sent:
            channel, sent = home, await home.send(**message)
        self.pings.append([channel.id, sent.id, self.engine.clock() + PING_STAYS])
        self.engine.set_meta("pings", self.pings)
        return channel, sent

    async def _clear_pings(self):
        """Delete the pings that have been up long enough."""
        for ping in [x for x in self.pings if self.engine.clock() >= x[2]]:
            channel = self._channel(ping[0])
            try:
                if channel:
                    await channel.get_partial_message(ping[1]).delete()
            except (discord.NotFound, discord.Forbidden):
                pass  # already gone, or not ours to delete any more
            except Exception as error:
                log.info("Couldn't delete an old ping, so I'll try again in a minute: %s", error)
                ping[2] = self.engine.clock() + 60
                continue
            self.pings.remove(ping)
        self.engine.set_meta("pings", self.pings)

    def _where(self, cfg, queue_channel):
        """A link to the queue's channel, for pings posted somewhere else."""
        elsewhere = queue_channel and cfg["ping_channel_id"] and str(cfg["ping_channel_id"]) != str(queue_channel)
        return f"\n👉 Queue up in <#{queue_channel}>" if elsewhere else ""

    def need(self, q):
        """A message asking for more players, or None if this queue asked recently."""
        if time.monotonic() - self.pinged.get(q["id"], float("-inf")) < PING_EVERY:
            return None
        self.pinged[q["id"]] = time.monotonic()
        role, left = q["config"]["ping_role_id"], q["size"] - len(q["players"])
        view = discord.ui.View(timeout=None)
        view.add_item(button("Join Queue", f"iq:join:{q['id']}", discord.ButtonStyle.success, emoji="🎮"))
        return {"view": view, "content": f"{f'<@&{role}> ' if role else ''}**{esc(q['name'])}** needs **{left} more** "
                           f"({len(q['players'])}/{q['size']}). {bar(len(q['players']), q['size'])}"
                           + self._where(q["config"], q["channel_id"]),
                "allowed_mentions": discord.AllowedMentions(
                    everyone=False, users=False, roles=[discord.Object(int(role))] if role else False)}

    async def ask_players(self, qid, uid):
        """Someone in the queue wants more players pinged. Returns what to tell them."""
        q = self.engine.queue_view(self.engine.queue(qid))
        if str(uid) not in [p["id"] for p in q["players"]]:
            raise QueueError("Join the queue first, then you can ping for players.")
        last = self.pinged.get(qid)
        message = self.need(q)
        if not message:
            again = time.time() + PING_EVERY - (time.monotonic() - last)
            raise QueueError(f"Players were pinged for this queue already. You can ping again {soon(again)}.")
        home = self._channel(q["channel_id"]) or self._channel(q["config"]["ping_channel_id"])
        try:
            if not home:
                raise QueueError("This queue has no channel to ping in.")
            channel, _ = await self._send_ping(q["config"], home, **message)
        except Exception:
            self.pinged.pop(qid, None)  # nobody was pinged, so there's nothing to wait for
            raise
        return f"Pinged for players in {channel.mention}. The next ping can go out in {duration(PING_EVERY)}."

    def _tag(self, uid):
        return tag(self.engine.user_view(uid))

    def _named(self, uid):
        return named(self.engine.user_view(uid))

    def _queue_news(self, qid, now):
        """The "Player Joined Queue!" line, worked out from who was shown last time."""
        before, line = self.lineup.get(qid, (now, ""))
        joined = [u for u in now if u not in before]
        # Players taken into a match didn't leave, so they aren't announced.
        left = [u for u in before if u not in now and not self.engine.active_match_of(u)]
        if joined:
            line = f"**Player Joined Queue!**\n{self._named(joined[-1])}\n\n"
        elif left:
            line = f"**Player Left Queue!**\n{self._named(left[-1])}\n\n"
        elif now != before:
            line = ""
        self.lineup[qid] = (now, line)
        return line

    # ---------- match ----------
    async def _sync_match(self, mid):
        row = self.engine.match(mid)
        if row["phase"] == "gather":
            lobby = self._channel(json.loads(row["config"])["lobby_channel_id"])
            if lobby:
                tests = [u for u in TEST_IDS if self.engine.active_match_of(u)]  # they count as there
                # Any voice channel will do: players can be moved from wherever they are.
                self.engine.arrive(mid, [*(u for c in self.guild.voice_channels for u in c.voice_states), *tests])
            else:
                self.engine.start_now(mid)
            row = self.engine.match(mid)
        info = json.loads(row["discord"])
        m = self.engine.match_view(row)
        if self.phases.get(mid) != m["phase"] and (m["phase"] in ACTIVE or mid in self.phases):
            self.phases[mid] = m["phase"]
            log.info("Match #%s (%s, %s) is now: %s%s", mid, m["queue"], self.guild_id, m["phase"], f", {m['reason']}" if m["reason"] else "")
            if m["phase"] not in ACTIVE:
                del self.phases[mid]
        home = self._channel(self.engine._one("SELECT channel_id FROM queues WHERE id=?",
                                              row["queue_id"])["channel_id"])
        if home and info.get("call") and not m["open"]:  # someone took the spot, or time ran out
            try:
                await (self._channel(info.get("call_in")) or home).get_partial_message(int(info["call"])).delete()
            except discord.NotFound:
                pass
            del info["call"]
            self.engine.save_discord(mid, info, closed=bool(row["closed"]))
        if m["phase"] in ACTIVE:
            if home:
                await self._show_match(m, json.loads(row["config"]), info, home)
                await self._dm_lobby(m, info)
        elif not row["closed"] and mid not in self.closing:
            await self._close_match(m, json.loads(row["config"]), info, home)
        else:
            await self._post_result(m, json.loads(row["config"]), info, home)  # a corrected result

    async def _lookup(self, players):
        """Discord members for these players, skipping anyone who has left the server."""
        found = []
        for p in players:
            if is_test_id(p["id"]):
                continue
            member = self.guild.get_member(int(p["id"]))
            if not member:
                try:
                    member = await self.guild.fetch_member(int(p["id"]))
                except discord.NotFound:
                    continue
            found.append(member)
        return found

    async def _show_match(self, m, cfg, info, home):
        mid, save = m["id"], lambda: self.engine.save_discord(m["id"], info)
        data = json.loads(self.engine.match(mid)["data"])
        m["lobby"], swaps = data.get("lobby"), data.get("swaps", [])
        everyone, me = self.guild.default_role, self.guild.me
        channel = self._channel(info.get("text")) or home
        ids = [p["id"] for p in m["players"]]
        if cfg["temp_channels"]:
            overwrites = {everyone: discord.PermissionOverwrite(view_channel=False),
                          me: discord.PermissionOverwrite(view_channel=True, send_messages=True)}
            for member in await self._lookup(m["players"]):
                overwrites[member] = discord.PermissionOverwrite(view_channel=True, send_messages=True)
            if self._admin_role():  # so they can see the channel they may be pinged in
                overwrites[self._admin_role()] = discord.PermissionOverwrite(view_channel=True, send_messages=True)
            if channel == home:
                channel = await self.guild.create_text_channel(f"match-{mid}", category=home.category,
                                                               overwrites=overwrites)
                info.update(text=str(channel.id), ids=ids)
                save()
            elif info.get("ids") != ids:
                await channel.edit(overwrites=overwrites)
                info["ids"] = ids
                save()
            if m["phase"] == "live" and m["team_size"] > 1:  # in a 1v1, everyone stays where they are
                await self._team_voice(m, info, home, save)

        dodges = sum(not s["new"] for s in swaps)
        if m["open"] and info.get("asked", 0) != dodges:
            due = m["deadline"] - SUB_WAIT + SUB_PING_AFTER
            if self.engine.clock() < due:
                self.due[mid] = due
            else:
                await self._ask_for_sub(m, info, home)
                info["asked"] = dodges
                save()

        # A new step gets a new message that pings people; votes only edit the current one.
        step = json.dumps([m["phase"], m["turn"], sorted(ids), m["voting"], m["staff_needed"]])
        embed, view = self._match_embed(m, cfg), self._match_view(m)
        shown = json.dumps([step, embed.to_dict(), view.to_components()])
        if self.shown.get(mid) == shown:
            return
        self.shown[mid] = shown
        panel = channel.get_partial_message(int(info["panel"])) if info.get("panel") else None
        if panel and info.get("step") == step:
            try:
                await panel.edit(embed=embed, view=view)
                return
            except discord.NotFound:
                pass
        past = self._past_step(m, info) if panel and channel != home else None
        ping = [m["turn"]] if m["turn"] else ids
        news = swaps[info.get("swaps", 0):]
        if news:
            ping = ids
        top = " ".join(map(self._tag, ping))
        if m["phase"] == "draft":
            first = not info.get("captains")  # name both once, then only ping whoever picks next
            text = f"{self._tag(m['turn'])}, you're a captain. {'You pick first' if first else 'Your turn to pick'}."
            top = f"{self._captains(m)}\n\n{text}" if first else f"👑 {text}"
            if news:
                top = " ".join(map(self._tag, ids)) + "\n" + top
            info["captains"] = True
        message = await channel.send("\n".join([top, *map(self._swap_text, news)]), embed=embed, view=view)
        info.update(panel=str(message.id), step=step, swaps=len(swaps), teams={p["id"]: p["team"] for p in m["players"]})
        save()
        if m["staff_needed"] and not info.get("staff_pinged"):
            await self._ping_admins(m, channel)
            info["staff_pinged"] = True
            save()
        if panel:
            try:
                if past:  # leave a record of the step, which is what makes the transcript worth reading
                    await panel.edit(embed=past, view=None)
                else:
                    await panel.delete()
            except discord.NotFound:
                pass

    async def _dm_lobby(self, m, info):
        """Send each player the game lobby's name and password, once. Subs get theirs when they come in."""
        told = info.get("told", [])
        new = [p for p in m["players"] if p["id"] not in told]
        if m["phase"] not in ("gather", "live") or not m.get("lobby") or not new:
            return
        info["told"] = told + [p["id"] for p in new]
        self.engine.save_discord(m["id"], info)  # first, so a restart can't send them twice
        host = next(p for p in m["players"] if p["team"] == 0)
        teams = {p["id"]: p["team"] for p in new}
        for member in await self._lookup(new):
            uid = str(member.id)
            text = (f"{icon('pad')} **{esc(m['queue'])}** match #{m['id']}: you're on {TEAM_DOTS[teams[uid]]} **{TEAMS[teams[uid]]}**.\n"
                    f"\nLobby name: **`{m['lobby']['name']}`**\nPassword: **`{m['lobby']['password']}`**\n"
                    + ("You make the lobby." if uid == host["id"] else f"{esc(host['name'])} makes the lobby.")
                    + (f"\n\nMatch channel: <#{info['text']}>" if info.get("text") else "")
                    + (f"\n{icon('voice')} Join a voice channel: play starts {soon(m['deadline'])}, or once everyone's there." if m["phase"] == "gather"
                       else f"\n{icon('clock')} Results are due {soon(m['deadline'])}." if m["deadline"] else ""))
            try:
                await member.send(text)
            except discord.HTTPException:
                log.info("Couldn't DM %s the lobby details. They're in the match channel too.", uid)

    async def _ask_for_sub(self, m, info, home):
        """Ping the queue's notification role about a match that's short a player."""
        queue = self.engine.queue(m["queue_id"])
        cfg = json.loads(queue["config"])
        role, was = cfg["ping_role_id"], self._channel(info.get("call_in")) or home
        view = discord.ui.View(timeout=None)
        view.add_item(button("Join Queue", f"iq:join:{m['queue_id']}", discord.ButtonStyle.success, emoji="🎮"))
        people = "1 more player" if m["open"] == 1 else f"{m['open']} more players"
        channel, message = await self._send_ping(
            cfg, home, content=f"{f'<@&{role}> ' if role else ''}**{esc(m['queue'])}** match #{m['id']} needs {people} after a dodge.\n"
            f"{icon('swap')} Join to take the spot. The match is called off <t:{int(m['deadline'])}:R>." + self._where(cfg, queue["channel_id"]), view=view,
            allowed_mentions=discord.AllowedMentions(everyone=False, users=False, roles=[discord.Object(int(role))] if role else False))
        old = info.get("call")
        info.update(call=str(message.id), call_in=str(channel.id))
        if old:
            try:
                await was.get_partial_message(int(old)).delete()
            except discord.NotFound:
                pass

    def _swap_text(self, swap):
        out = f"**{esc(self.engine.user_view(swap['out'])['name'])}**"
        if swap.get("back"):
            return f"🔁 {self._tag(swap['out'])} is back. Everyone who isn't ready yet, press **Ready**."
        if not swap["new"]:
            return f"🔁 {out} dodged and nobody's waiting. They have a minute to come back before I ask for a sub. If you aren't ready yet, press **Ready**."
        if swap["dodged"]:
            return f"🔁 {out} dodged. {self._tag(swap['new'])} is in from the queue. Everyone who isn't ready yet, press **Ready**."
        return f"🔁 {self._tag(swap['new'])} is in for {out}."

    def _past_step(self, m, info):
        """What a finished step's message turns into, or None if it isn't worth keeping."""
        phase, turn, ids, *_ = json.loads(info["step"])
        if phase == m["phase"] and phase not in ("ready", "draft"):
            return None  # only the wording or a player changed
        votes = lambda kind, labels: "\n".join(
            f"{label}: **{len(who)}**" + (f" ({self.names(who)})" if who else "")
            for choice, label in labels.items() for who in [m["votes"][kind].get(choice, [])])
        if phase == "ready":
            title, text = "Ready-up", ("Not everyone was ready, so the lineup changed." if m["phase"] == "ready"
                                       else f"Everyone readied up: {self.names(ids)}")
        elif phase == "teamvote":
            title, text = "Match vote", "\n\n".join(votes(kind, labels) for kind, labels in VOTES.items() if m["votes"][kind])
            text = (text or "Nobody voted.") + f"\n\nMMR **{'on' if m['ranked'] else 'off'}**" + (
                f", **{METHODS[m['method']].lower()}** teams" if m["method"] and m["team_size"] > 1 else "")
        elif phase == "draft":
            before = info.get("teams", {})
            new = [p for p in m["players"] if p["team"] is not None and before.get(p["id"]) is None]
            side = next((p["team"] for p in m["players"] if p["id"] == turn), None)
            picked, rest = [p["id"] for p in new if p["team"] == side], [p["id"] for p in new if p["team"] != side]
            if not picked:
                return None
            title, text = "Draft", f"**{self.names([turn])}** picked **{self.names(picked)}**." + (
                f"\n**{self.names(rest)}** went to the other team." if rest else "")
        elif phase == "mapvote":
            title, text = "Map vote", votes("map", {x: esc(x) for x in m["maps"]}) + f"\n\nMap: **{esc(m['map'])}**"
        elif phase == "gather":
            embed = discord.Embed(title=f"{icon('people')} Teams", color=OFF)
            for team in (0, 1):
                embed.add_field(name=f"{TEAM_DOTS[team]} {TEAMS[team]}", value=team_lines(m, team))
            return embed
        else:
            return None
        mark = {"Ready-up": "check", "Match vote": "check", "Draft": "crown", "Map vote": "pin"}[title]
        return discord.Embed(title=f"{icon(mark)} {title}", description=text, color=OFF)

    def _admin_role(self):
        chosen = self.engine.get_meta("admin_role", 0)
        options = [chosen] if chosen else self.staff_roles[::-1]  # the last listed is the one to ping
        return next((role for r in options if (role := self.guild.get_role(r))), None)

    async def _ping_admins(self, m, channel):
        role, owner = self._admin_role(), f"<@{self.guild.owner_id}>"
        # Discord ignores a bot's mention of a role that isn't mentionable, so ping the owner too.
        who = owner if not role else role.mention if role.mentionable else f"{role.mention} {owner}"
        why = {"tie": "The vote is tied", "none": "Nobody voted" if m["report_mode"] == "players" else "No result yet"}
        view, mid = discord.ui.View(timeout=None), m["id"]
        for team in (0, 1):
            view.add_item(button(f"{TEAMS[team]} won", f"iq:settle:{mid}:{team}", TEAM_STYLES[team], emoji=TEAM_DOTS[team]))
        view.add_item(button("Cancel match", f"iq:settle:{mid}:none", discord.ButtonStyle.danger, emoji="✖️", row=1))
        await channel.send(f"{who} {why[m['staff_needed']]} for match #{mid}. Who won?", view=view,
                           allowed_mentions=discord.AllowedMentions(everyone=False, roles=True, users=True))

    def _settle(self, user, mid, choice):
        role = self._admin_role()
        if not self.is_staff(user) and not (role and any(r.id == role.id for r in user.roles)):
            return "Only admins can settle this."
        self.engine.settle(int(mid), None if choice == "none" else int(choice), user.id)
        return f"Match #{mid} settled."

    def voice(self, member, before, after):
        """Someone joined, left or switched voice: their match may be waiting for that."""
        if before.channel != after.channel:
            match = self.engine.active_match_of(member.id)
            if match and match["phase"] in ("gather", "live"):
                self._changed("match", match["id"])

    async def _move(self, uid, channel):
        """Move someone who is connected to voice. False if they aren't, or it didn't work."""
        for member in await self._lookup([{"id": uid}]):
            try:
                await member.move_to(channel)
                return True
            except discord.Forbidden:
                log.warning("Couldn't move %s. The bot needs Move Members, and Connect in that channel.", uid)
            except discord.HTTPException:
                pass  # they disconnected in the meantime
        return False

    async def _team_voice(self, m, info, home, save):
        """Make each team's voice channel and bring its players in.

        Each player is moved once, so nobody is dragged back if they step out.
        Anyone who connects late is moved when they do. Others can't join. Everyone in the server sees the channels
        if they can see the lobby, even people whose roles don't let them see much else.
        """
        lobby = self._channel(json.loads(self.engine.match(m["id"])["config"])["lobby_channel_id"])
        seen = True if lobby and lobby.permissions_for(self.guild.default_role).view_channel else None
        for team in (0, 1):
            key, players = f"voice{team}", [p for p in m["players"] if p["team"] == team]
            name = f"{TEAMS[team]} - #{m['id']}"
            ids = [p["id"] for p in players]
            voice = self._channel(info.get(key))
            if voice and info.get(key + "_ids") == ids:
                continue
            gone = set(info.get(key + "_ids", [])) - set(ids)
            members = await self._lookup(players)
            overwrites = {self.guild.default_role: discord.PermissionOverwrite(view_channel=seen, connect=False),
                          self.guild.me: discord.PermissionOverwrite(view_channel=True, connect=True,
                                                                     move_members=True)}
            overwrites.update({p: discord.PermissionOverwrite(view_channel=True, connect=True) for p in members})
            if voice:
                await voice.edit(overwrites=overwrites)
            else:
                voice = await self.guild.create_voice_channel(name, category=home.category,
                                                              overwrites=overwrites)
            info.update({key: str(voice.id), key + "_ids": ids})
            save()
            for uid in gone:  # swapped out by staff
                if int(uid) in voice.voice_states:
                    await self._send_back(m["id"], info, uid)
        connected = {str(u): c.id for c in self.guild.voice_channels for u in c.voice_states}
        for p in m["players"]:
            uid, target = p["id"], self._channel(info[f"voice{p['team']}"])
            if uid in connected and uid not in info.get("moved", []):
                if connected[uid] != target.id:  # remember where to put them back
                    info["from"] = {**info.get("from", {}), uid: str(connected[uid])}
                    save()
                if connected[uid] == target.id or await self._move(uid, target):
                    info["moved"] = [*info.get("moved", []), uid]
                    save()

    def _return_channel(self, mid):
        cfg = json.loads(self.engine.match(mid)["config"])
        return self._channel(cfg["return_channel_id"]) or self._channel(cfg["lobby_channel_id"])

    async def _send_back(self, mid, info, uid):
        """Put someone back in the room they were pulled from, or the main one if that isn't possible."""
        for channel in (self._channel(info.get("from", {}).get(uid)), self._return_channel(mid)):
            if channel and await self._move(uid, channel):
                return

    async def _close_voice(self, mid, info):
        """Send everyone in the team channels back where they came from, then delete them."""
        for key in ("voice0", "voice1"):
            voice = self._channel(info.get(key))
            if not voice:
                continue
            for uid in list(voice.voice_states):
                await self._send_back(mid, info, str(uid))
            await self._delete(voice, mid)

    async def _delete(self, channel, mid):
        try:
            await channel.delete(reason=f"Match #{mid} is over")
        except discord.NotFound:
            pass
        except discord.HTTPException as exc:
            log.warning("couldn't delete a channel for match %s: %s", mid, exc)

    def _captains(self, m):
        return f"{icon('crown')} **Captains**\n" + "\n".join(f"{TEAM_DOTS[t]} {TEAMS[t]}: {self._tag(uid)}" for t, uid in enumerate(m["captains"]))

    def _match_embed(self, m, cfg):
        until = soon(m["deadline"]) if m["deadline"] else ""
        title, clock, size = f"{m['queue']} · Match #{m['id']}", icon("clock"), len(m["players"]) + m["open"]
        if m["phase"] == "ready":
            ready = sum(p["ready"] for p in m["players"])
            text = (f"{icon('swap')} **Waiting for a sub.**\n{clock} The match is called off {until} if nobody joins." if m["open"] else
                    f"**Match found. Press Ready.**\n{clock} Ready-up closes {until}.") + f"\n\n**Ready {ready}/{size}** {bar(ready, size)}\n" + "\n".join(
                [*(f"{icon('check' if p['ready'] else 'wait')} {named(p)}" for p in m["players"]), *["➖ Open spot"] * m["open"]])
            return discord.Embed(title=title, description=text, color=ACT).set_thumbnail(url=badge(self.link, m["team_size"]))
        players_say, asked = m["report_mode"] == "players", bool(m["staff_needed"])
        # First what's happening or what to press, then how long there is.
        head = {
            "teamvote": lambda: f"**Vote on this match.**\n{clock} Voting ends {until}.\n\n" + "\n".join(
                {"mmr": f"{icon('mmroff')} **Disable MMR**: MMR is on. To play without it, {m['needed']} of you need to press this.",
                 "team": f"{icon('crown')} **Captains**: two random captains take turns picking.\n"
                         f"{icon('dice')} **Random teams**: the bot mixes everyone up."}[k] for k in m["deciding"]),
            "draft": lambda: f"➡️ {self._named(m['turn'])} **is picking now.**\n{clock} Auto-pick {until}.\n\n"
                             f"{icon('crown')} The captains, and who picks first, were chosen at random.",
            "mapvote": lambda: f"{icon('pin')} **Vote for the map.**\n{clock} Voting ends {until}.",
            "gather": lambda: f"{icon('voice')} **Teams are set. Everyone join any voice channel,** like <#{cfg['lobby_channel_id']}>.\n"
                              f"{clock} You'll be moved to your team's channel once all of you are in voice, or {until}.",
            "live": lambda: (f"{icon('warn')} **{'Votes are tied' if m['staff_needed'] == 'tie' else 'Nobody voted'}, so an admin has been "
                             "pinged.**\nA majority vote still settles it." if asked and players_say
                             else f"{clock} **Waiting for staff to record the result.**" if asked
                             else f"**Who won? Vote now.**\n{clock} Most votes wins. Voting closes {until}, or once most of you agree." if m["voting"]
                             else f"{icon('live')} **Game on.** " + ("Vote for the team that won when you're done." if players_say
                                                                    else "Staff will record the result.")
                             + (f"\n{clock} Results are due {until}. After that, an admin is asked." if until else "")),
        }[m["phase"]]()
        parts, facts = [head], []
        if m["phase"] == "gather":
            missing = [p for p in m["players"] if p["id"] not in m["here"]]
            parts.append(f"**In voice {size - len(missing)}/{size}** {bar(size - len(missing), size)}\n**Still missing:** " + ", ".join(map(named, missing)))
        if m["best_of"] > 1:
            facts.append(f"{icon('swords')} Best of {m['best_of']}")
        if m["map"]:
            facts.append(f"{icon('pin')} {'First map' if m['best_of'] > 1 else 'Map'}: **{esc(m['map'])}**")
        if m["phase"] != "teamvote" and not m["ranked"]:
            facts.append(f"{icon('mmroff')} MMR is off")
        if facts:
            parts.append(" · ".join(facts))
        if m["phase"] == "live" and m["games"]:
            won = [g["winner"] for g in m["games"]]
            parts.append(f"**Series so far:** {TEAM_DOTS[0]} Blue **{won.count(0)} - {won.count(1)}** Orange {TEAM_DOTS[1]}")
        embed = discord.Embed(title=title, description="\n\n".join(parts),
                              color=LIVE if m["phase"] == "live" and not m["voting"] and not asked else ACT)
        if m["phase"] != "teamvote":
            for team in (0, 1):
                embed.add_field(name=f"{TEAM_DOTS[team]} {TEAMS[team]}" + (f" · {m['skill'][team]} MMR" if m["skill"][team] else ""), value=team_lines(m, team))
        if m["phase"] in ("gather", "live") and m.get("lobby"):
            host = next(p for p in m["players"] if p["team"] == 0)
            embed.add_field(name=f"{icon('pad')} Game lobby", inline=False, value=f"Name: **`{m['lobby']['name']}`**\nPassword: "
                            f"**`{m['lobby']['password']}`**\n{named(host)} makes the lobby.")
        if m["phase"] == "live" and players_say:
            ways = []
            if self.replays_on(self.engine.match(m["id"])):
                ways.append(f"{icon('film')} **Replays:** add them and I'll score each game and save everyone's stats.")
            if self.scoreboards_on(m["queue_id"]):
                ways.append(f"{icon('camera')} **Scoreboard:** post a picture of the scoreboard here after each game, and I'll score it.")
            if ways:
                embed.add_field(name="Or let me score it", inline=False, value="\n".join(ways))
        free = [p for p in m["players"] if p["team"] is None]
        if m["phase"] == "draft" and free:
            embed.add_field(name="Available", inline=False,
                            value="\n".join(f"{rank_mark(p)}{named(p)} {p['mmr']}" + ("" if rank_mark(p) else f" · {rank_text(p)}") for p in free))
        cancels = len(m["votes"]["cancel"].get("yes", []))
        if cancels:
            embed.set_footer(text=f"Votes to cancel: {cancels} of {m['needed']}")
        return embed

    def _match_view(self, m):
        mid, view, style = m["id"], discord.ui.View(timeout=None), discord.ButtonStyle
        count = lambda kind, choice: len(m["votes"][kind].get(choice, []))
        last = {"teamvote": 2, "mapvote": 4}.get(m["phase"], 1)  # the row under the votes, so nobody cancels by accident
        if m["phase"] == "ready":
            view.add_item(button("Ready", f"iq:ready:{mid}", style.success, emoji="✅"))
            view.add_item(button("Decline", f"iq:decline:{mid}", style.danger, emoji="✖️"))
        elif m["phase"] == "teamvote":
            for row, kind in enumerate(m["deciding"]):  # one row of buttons per question
                for key, label in VOTES[kind].items():
                    view.add_item(button(f"{label} ({count(kind, key)}/{m['needed']})", f"iq:vote:{mid}:{kind}:{key}",
                                         VOTE_LOOKS[key][0], emoji=VOTE_LOOKS[key][1], row=row))
        elif m["phase"] == "mapvote":
            for i, name in enumerate(m["maps"]):
                view.add_item(button(f"{name} ({count('map', name)})", f"iq:vote:{mid}:map:{i}", style.primary, emoji="🗺️"))
        elif m["phase"] == "draft":
            free = [p for p in m["players"] if p["team"] is None]
            captain = next(p["name"] for p in m["players"] if p["id"] == m["turn"])
            view.add_item(discord.ui.Select(custom_id=f"iq:pick:{mid}", placeholder=f"👑 {captain[:100]}, pick a player", options=[
                discord.SelectOption(label=p["name"][:100], value=p["id"], description=f"{p['mmr']} · {rank_text(p, icon=False)}",
                                     emoji=RANK_EMOJI.get(p["rank"]["icon"]) if p["rank"] else None)
                for p in free]))
        elif m["phase"] == "gather":
            view.add_item(button(f"Start without waiting ({count('start', 'yes')}/{m['needed']})",
                                 f"iq:vote:{mid}:start:yes", style.success, emoji="▶️"))
        elif m["report_mode"] == "players":
            for choice in m["results"]:
                won = read_result(choice)
                view.add_item(button(f"{result_label(choice)} ({count('winner', choice)}/{m['needed']})", f"iq:vote:{mid}:winner:{choice}",
                                     TEAM_STYLES.get(won, style.secondary), emoji=TEAM_DOTS.get(won, "🤝"), row=0))
        if m["phase"] == "live" and self.replays_on(self.engine.match(mid)):
            view.add_item(button("Add replays", f"iq:replays:{mid}", emoji="🎞️", row=1))
        if m["phase"] != "ready":
            view.add_item(button("Cancel match", f"iq:vote:{mid}:cancel:yes", style.danger,
                                 emoji="✖️", row=last))
        if self.link():
            view.add_item(url_button("Match page", self.link(f"/match/{mid}"), emoji="🔗", row=last))
        return view

    def _wants_card(self, m):
        """Whether to remind players that replays would give this match a report card."""
        return m["phase"] == "done" and not m["games"] and self.replays_on(self.engine.match(m["id"]))

    def _result_embed(self, m, remind=False):
        if m["phase"] == "cancelled":
            return discord.Embed(title=f"{m['queue']} · Match #{m['id']}", color=OFF,
                                 description=f"{icon('cancel')} **Cancelled:** {m['reason']}.\nNo ratings changed.")
        head = f"{'🤝 Tie' if m['winner'] == TIE else icon('trophy') + ' ' + TEAMS[m['winner']] + ' won'} · {m['queue']} #{m['id']}"
        embed = discord.Embed(title=head, color=TEAM_COLORS.get(m["winner"], OFF), timestamp=at(m["finished_at"]))
        for team in (0, 1):
            won = m["winner"] == team
            score = f" {m['score'][team]}" if m["score"] else ""
            embed.add_field(name=f"{TEAM_DOTS[team]} {TEAMS[team]}{score}{' · Won' if won else ''}", value=team_lines(m, team))
        if m["mvp"]:
            count = len(m["votes"]["mvp"][m["mvp"]])
            embed.add_field(name=f"{icon('mvp')} MVP", inline=False,
                            value=f"{self._named(m['mvp'])} with {count} vote{'' if count == 1 else 's'}")
        if remind and self._wants_card(m):
            embed.add_field(name=f"{icon('film')} Want a report card?", inline=False, value=(
                "If you played, press **Add replays** below to get a card with everyone's stats. They count on the "
                f"leaderboard too. Open until <t:{int(m['finished_at'] + REPLAY_WINDOW)}:D>."))
        if not m["ranked"]:
            embed.set_footer(text="MMR was off for this match")
        elif m["sigma"] is not None:
            moved = [abs(p["delta"]) for p in m["players"] if p["delta"] is not None]
            embed.set_footer(text=f"Average MMR change ±{sum(moved) / len(moved):.0f} · Average sigma {m['sigma']} (how unsure the bot is of everyone's MMR)")
        return embed

    def _result_view(self, m):
        view, blue = discord.ui.View(timeout=None), discord.ButtonStyle.primary
        if m["phase"] == "cancelled":
            if m["reverted"]:
                view.add_item(button("Restore result", f"iq:restore:{m['id']}", emoji="↩️"))
            return view
        asked = len(m["votes"]["rematch"].get("yes", []))
        view.add_item(button("Run It Back", f"iq:again:{m['id']}", discord.ButtonStyle.success, emoji="🔁"))
        view.add_item(button(f"Rematch ({asked}/{m['needed']})" if asked else "Rematch Same Teams", f"iq:rematch:{m['id']}", blue,
                             disabled=bool(m["rematch"]), emoji="⚔️"))
        view.add_item(button("Vote MVP", f"iq:mvp:{m['id']}", blue, emoji="🏆"))
        if m["transcript"]:
            view.add_item(button("Transcript", f"iq:transcript:{m['id']}", emoji="📜"))
        if self.replays_on(self.engine.match(m["id"])):
            view.add_item(button("Add replays", f"iq:replays:{m['id']}", emoji="🎞️"))
        view.add_item(button("Revert", f"iq:revert:{m['id']}", emoji="↩️"))
        if self.link():
            view.add_item(url_button("View match", self.link(f"/match/{m['id']}"), emoji="🔗"))
        return view

    async def _post_result(self, m, cfg, info, home):
        embed = self._result_embed(m, remind=True)
        if info.get("result"):
            old = self._channel(info["result_channel"])
            if old:
                changes = {}
                redrawn = m["card"] != info.get("card")  # only sent again when it looks different
                # Results posted before "with_card" existed have their card on them, unless it got a post of its own.
                if redrawn and info.setdefault("with_card", bool(info.get("card")) and not info.get("card_post")):
                    picture = await self.report_card(m)
                    changes["attachments"] = [picture] if picture else []
                elif redrawn:
                    await self._post_card(m, info, old)
                try:
                    await old.get_partial_message(int(info["result"])).edit(
                        embed=embed, view=self._result_view(m), **changes)
                    if redrawn:
                        info["card"] = m["card"]
                        self.engine.save_discord(m["id"], info, closed=bool(self.engine.match(m["id"])["closed"]))
                except discord.NotFound:
                    pass
            return False
        channel = self._channel(cfg["results_channel_id"]) or home
        if not channel or m["phase"] != "done":
            return False
        picture = await self.report_card(m)
        message = await channel.send(embed=embed, view=self._result_view(m), silent=True,
                                     allowed_mentions=NO_PINGS, **({"file": picture} if picture else {}))
        info.update(card=m["card"], with_card=bool(picture), result=str(message.id), result_channel=str(channel.id))
        self.engine.save_discord(m["id"], info, closed=bool(self.engine.match(m["id"])["closed"]))
        if m["streaks"]:
            try:
                await channel.send(self.streak_news(m), silent=True, allowed_mentions=NO_PINGS)
            except discord.HTTPException as error:
                log.warning("Couldn't post the streaks after match #%s: %s", m["id"], error)
        return channel == home

    def streak_news(self, m):
        """Who's on a run of wins after this match, and whose just ended."""
        won = [named(p) for p in m["players"] if p["team"] == m["winner"]]
        by = " and ".join([", ".join(won[:-1]), won[-1]] if len(won) > 1 else won)
        best = lambda streaks: sorted(streaks.items(), key=lambda s: -s[1])
        return "\n".join([*(f"{icon('fire')} **Win streak!** {self._named(u)} has won **{n} in a row**!" for u, n in best(m["streaks"]["on"])),
                          *(f"{icon('ice')} **Win streak over!** {by} ended {self._named(u)}'s **{n}-win streak**." for u, n in best(m["streaks"]["ended"]))])

    async def _post_card(self, m, info, channel):
        """Replays came in after the result: post the card where people will see it. More of them update that post."""
        picture = await self.report_card(m)
        post = channel.get_partial_message(int(info["card_post"])) if info.get("card_post") else None
        try:
            if post and picture:
                await post.edit(attachments=[picture])
            elif post:
                del info["card_post"]
                await post.delete()
            elif picture:
                message = await channel.send(f"{icon('chart')} Report card for **{esc(m['queue'])}** match #{m['id']}", file=picture,
                                             silent=True, allowed_mentions=NO_PINGS)
                info["card_post"] = str(message.id)
        except discord.NotFound:
            pass  # someone deleted it

    async def _close_match(self, m, cfg, info, home):
        self.closing.add(m["id"])  # until a restart, only one close per match
        self.shown.pop(m["id"], None)
        await self._close_voice(m["id"], info)
        buried = await self._post_result(m, cfg, info, home)
        text = self._channel(info.get("text"))
        panel_channel = text or home
        if panel_channel and info.get("panel"):
            embed, votes = self._result_embed(m), m["votes"]["winner"]
            if text and votes:
                embed.add_field(name="Votes", inline=False, value="\n".join(
                    f"{result_label(c)}: {self.names(votes[c])}" for c in m["results"] if c in votes))
            try:
                await panel_channel.get_partial_message(int(info["panel"])).edit(embed=embed, view=None)
            except discord.NotFound:
                pass
        if text:
            closing = "This channel closes in 30 seconds."
            again = discord.ui.View(timeout=None)
            again.add_item(button("Run It Back", f"iq:again:{m['id']}", discord.ButtonStyle.success, emoji="🔁"))
            if m["phase"] == "done":
                closing += " Press **Run It Back** to go straight back into the queue."
            if self._wants_card(m) and info.get("result_channel"):
                closing += (f"\n\n{icon('film')} **Got the replays?** Press **Add replays** on the result in <#{info['result_channel']}> "
                            "to get a report card with everyone's stats.")
            await text.send(closing, **({"view": again} if m["phase"] == "done" else {}))
        self._spawn(self._remove_channels(m["id"], 30 if text else 0))
        if buried:  # keep the join button at the bottom of the channel
            await self._sync_queue(m["queue_id"], repost=True)

    async def _remove_channels(self, mid, delay):
        await asyncio.sleep(delay)
        info = json.loads(self.engine.match(mid)["discord"])
        text = self._channel(info.get("text"))
        if text:
            await self._save_transcript(mid, text)
        for key in ("voice0", "voice1", "text"):
            channel = self._channel(info.get(key))
            if channel:
                await self._delete(channel, mid)
        if self.engine.match(mid)["phase"] not in ACTIVE:
            self.engine.save_discord(mid, info, closed=True)

    async def _save_transcript(self, mid, channel):
        def name_of(kind, ident):
            if kind == "@":
                return "@" + self.engine.user_view(ident)["name"]
            found = self.guild.get_role(int(ident)) if kind == "@&" else self.guild.get_channel(int(ident))
            return ("@" if kind == "@&" else "#") + (found.name if found else "deleted")

        try:
            async with asyncio.timeout(120):
                # Pictures fill the disk quickly, so only the owner's server keeps them.
                self.engine.save_transcript(mid, *await transcript.capture(
                    channel, name_of, transcript.MAX_IMAGES if self.home else 0))
        except discord.NotFound:
            pass  # someone deleted the channel first
        except Exception:  # never leave a dead channel behind over this
            log.exception("couldn't save the transcript of match %s", mid)

    def transcript_reply(self, mid):
        m = self.engine.match_view(self.engine.match(mid))
        text = transcript.as_text(m, self.engine.transcript(mid))
        reply = {"content": f"Transcript of {esc(m['queue'])} match #{mid}.",
                 "file": discord.File(io.BytesIO(text.encode("utf-8-sig")), f"match-{mid}.txt")}
        if self.link():
            reply["view"] = discord.ui.View(timeout=None)
            reply["view"].add_item(url_button("Open in the portal", self.link(f"/transcript/{mid}"), emoji="📜"))
        return reply

    # ---------- rank roles ----------
    async def _sync_roles(self, uid):
        managed = {int(r["role_id"]) for r in self.engine.ranks() if r["role_id"]}
        if not managed or not str(uid).isdigit() or is_test_id(uid):
            return
        try:
            member = await self.guild.fetch_member(int(uid))
        except discord.NotFound:
            return
        rank = self.engine.top_rank(uid)
        want = {int(rank["role_id"])} if rank and rank["role_id"] else set()
        have = {r.id for r in member.roles} & managed
        if have - want:
            await member.remove_roles(*map(discord.Object, have - want), reason="Rank changed")
        if want - have:
            await member.add_roles(*map(discord.Object, want - have), reason="Rank changed")

    # ---------- clicks ----------
    def remember(self, user):
        self.engine.upsert_user(user.id, real_name(self.engine, user), user.display_avatar.with_size(128).url)

    async def pressed(self, interaction):
        custom_id = (interaction.data or {}).get("custom_id", "")
        if interaction.type is discord.InteractionType.modal_submit and custom_id.startswith("iq:sent:"):
            self.remember(interaction.user)
            return await self._replays_sent(interaction, int(custom_id.split(":")[2]))
        if interaction.type is not discord.InteractionType.component or not custom_id.startswith("iq:"):
            return
        log.info("%s pressed %s", interaction.user, " ".join(custom_id.split(":")[1:]))
        try:
            self.remember(interaction.user)
            parts = custom_id.split(":")[1:]
            if parts[0] == "toggle":
                reply = await self.toggle_role(interaction.user, parts[1])
            elif parts[0] == "ping":
                reply = await self.ask_players(int(parts[1]), interaction.user.id)
            elif parts[0] == "mine":
                return await self.my_stats(interaction, int(parts[1]))
            elif parts[0] == "stay":
                return await self.answer_check(interaction, int(parts[1]), True)
            elif parts[0] == "alert":
                reply = self.alert(int(parts[1]), interaction.user.id)
            elif parts[0] == "rank":
                reply = await medals.choose(self, interaction.user, parts[1])
            elif parts[0] == "settle":
                reply = self._settle(interaction.user, parts[1], parts[2])
            elif parts[0] == "game":
                return await self._vote_game(interaction, int(parts[1]), int(parts[2]), parts[3])
            elif parts[0] in ("revert", "restore"):
                return await self.ask_revert(interaction, int(parts[1]), parts[0] == "restore")
            elif parts[0] == "page":
                return await interaction.response.edit_message(
                    **self.board(self.engine.queue(int(parts[1])), int(parts[2])), allowed_mentions=NO_PINGS)
            elif parts[0] == "replays":
                return await interaction.response.send_modal(self.replay_form(int(parts[1]), interaction.user))
            else:
                if parts[0] == "again":  # the same as joining the queue that match was in
                    parts = ["join", str(self.engine.match(int(parts[1]))["queue_id"])]
                if parts[0] == "join":
                    await self.check_roles(int(parts[1]), interaction.user.id)
                reply = self._click(str(interaction.user.id), parts, interaction.data)
        except QueueError as exc:
            reply = str(exc)
            log.info("%s was told: %s", interaction.user, reply)
        except discord.Forbidden:
            log.warning("Discord didn't allow what %s pressed: %s", interaction.user, custom_id)
            reply = "I'm not allowed to do that. Staff: move my role higher in Server Settings > Roles."
        except Exception:
            log.exception("button failed: %s", custom_id)
            reply = "Something went wrong. Try again."
        if isinstance(reply, str):
            await interaction.response.send_message(reply, ephemeral=True, delete_after=15)
        else:
            await interaction.response.send_message(**reply, ephemeral=True, delete_after=120)

    def _click(self, uid, parts, data):
        e, action, ident = self.engine, parts[0], int(parts[1])
        if action == "join":
            return self.joined(e.join(ident, uid), ident)
        if action == "accept":
            return f"You're in a party with {self.names(u for u in e.accept(ident, uid) if u != str(uid))}. " \
                   "When one of you joins a queue, everyone does."
        if action == "leave":
            e.leave(ident, uid)
            return "You left the queue."
        if action == "ready":
            e.ready(ident, uid)
            return "You're ready."
        if action == "decline":
            e.decline(ident, uid)
            return "You declined the match." + self._way_back(ident, uid)
        if action == "pick":
            e.pick(ident, uid, data["values"][0])
            return "Picked."
        if action == "board":
            return {**self.board(e.queue(ident)), "allowed_mentions": NO_PINGS}
        if action == "transcript":
            return self.transcript_reply(ident)
        if action == "rematch":
            e.vote_rematch(ident, uid)
            return "Rematch vote updated. It starts once most players agree, with the same teams."
        if action == "mvp":
            m = e.match_view(e.match(ident))
            others = [p for p in m["players"] if p["id"] != uid]
            if len(others) == len(m["players"]):
                raise QueueError("You're not in this match.")
            view = discord.ui.View(timeout=None)
            view.add_item(discord.ui.Select(custom_id=f"iq:mvppick:{ident}", placeholder="Choose the MVP", options=[
                discord.SelectOption(label=p["name"][:100], value=p["id"]) for p in others]))
            return {"content": f"Who was MVP of match #{ident}?", "view": view}
        if action == "mvppick":
            e.vote_mvp(ident, uid, data["values"][0])
            return "MVP vote saved."
        kind, choice = parts[2], parts[3]
        if kind == "map":
            maps = e.match_view(e.match(ident))["maps"]
            if not choice.isdigit() or int(choice) >= len(maps):
                raise QueueError("That vote isn't open right now.")
            choice = maps[int(choice)]
        e.vote(ident, uid, kind, choice)
        return "Vote updated. Press the same button again to take it back."

    def names(self, uids):
        return ", ".join(esc(self.engine.user_view(u)["name"]) for u in uids)

    def joined(self, added, qid):
        match = self.engine.active_match_of(added[0])
        if match:
            ready = f" Ready-up closes {soon(match['deadline'])}." if match["phase"] == "ready" and match["deadline"] else ""
            return f"You're in, and match #{match['id']} is on!{ready}"
        ends = self.engine.queue_view(self.engine.queue(qid))["resets_at"]
        party = f" with {self.names(added[1:])}" if len(added) > 1 else ""
        return f"You're in{party}. You'll be pinged when a match is found. If nobody else joins, I'll ask if you still want to queue {soon(ends)}."

    def board(self, q, page=0):
        """One page of the leaderboard, with buttons to turn it if there are more."""
        players = self.engine.leaderboard(q["id"])
        pages = max(1, -(-len(players) // BOARD_PAGE))
        page = max(0, min(page, pages - 1))
        found = {"embed": self._board_embed(q, players, page)}
        if pages > 1:
            view = discord.ui.View(timeout=None)
            view.add_item(button("Previous", f"iq:page:{q['id']}:{page - 1}", disabled=page == 0, emoji="◀️"))
            view.add_item(button(f"Page {page + 1} of {pages}", f"iq:page:{q['id']}:now", disabled=True))
            view.add_item(button("Next", f"iq:page:{q['id']}:{page + 1}", disabled=page == pages - 1, emoji="▶️"))
            found["view"] = view
        return found

    def _board_embed(self, q, players, page):
        lines = [f"`{p['position']:>{len(str(len(players)))}}` {named(p)} {p['mmr']} · {rank_text(p)} · {p['wins']}-{p['losses']}"
                 f"{day_text(p['day'])}" for p in players[page * BOARD_PAGE:(page + 1) * BOARD_PAGE]]
        embed = discord.Embed(title=f"{icon('trophy')} {q['name']} leaderboard · Season {q['season']}", color=INFO,
                              url=self.link(f"/leaderboard/{q['id']}"),
                              description="\n".join(lines) or "No matches played yet.").set_footer(
                                  text=f"{len(players)} player{'' if len(players) == 1 else 's'} · Arrows show the past 24 hours")
        if players and players[0]["avatar"]:
            embed.set_thumbnail(url=players[0]["avatar"])
        return embed



class Commands(app_commands.CommandTree):
    """Slash commands, shared by every server. Each run is told which server it's for before anything else."""

    async def interaction_check(self, interaction):
        server = self.client.servers.get(interaction.guild_id)
        if server:
            HERE.set(server)
            return True
        if interaction.type is discord.InteractionType.application_command:
            log.info("%s used a command before the bot was ready", interaction.user)
            await interaction.response.send_message(
                "I'm still getting ready. Try again in a moment." if interaction.guild_id else "Use this in a server.",
                ephemeral=True)
        return False

    async def on_error(self, interaction, error):
        cause = getattr(error, "original", error)
        if isinstance(cause, QueueError):
            text = str(cause)
        elif isinstance(cause, app_commands.MissingPermissions):
            text = "You need the Manage Server permission for that."
        elif isinstance(cause, app_commands.CheckFailure):
            text = "Only staff can use that command."
        else:
            log.error("command failed", exc_info=cause)
            text = "Something went wrong. Try again."
        log.info("%s used /%s and was told: %s", interaction.user, interaction.command and interaction.command.qualified_name, text)
        send = interaction.followup.send if interaction.response.is_done() else interaction.response.send_message
        await send(text, ephemeral=True)
        HERE.get().sink(interaction.channel_id, True)


class Bot(discord.Client):
    """The connection to Discord, shared by every server the bot is in."""

    def __init__(self, engine, settings):
        """engine is the database of the owner's own server. The rest are kept in data/servers."""
        intents = discord.Intents.none()  # nothing privileged is needed
        intents.guilds = intents.voice_states = intents.guild_messages = True
        super().__init__(intents=intents, max_messages=None, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False))
        self.settings = settings
        self.lost = 0  # when the connection to Discord dropped, or 0 while it's fine
        self.tree = Commands(self, allowed_contexts=app_commands.AppCommandContext(guild=True, dm_channel=False, private_channel=False),
                             allowed_installs=app_commands.AppInstallationType(guild=True, user=False))
        self.copilot = None  # the copilot-log channel, set when the site starts
        self.news = asyncio.Event()  # something changed that the status may mention
        self.status_turn, self.status_live = 0, ""  # which line is showing, and the last news about queues
        self.shown_status = ""
        self.status_news = ""  # a line that came up out of turn
        self.status_played = None
        self.jobs: set[asyncio.Task] = set()
        self.servers: dict[int, Server] = {}
        self.home = self.servers[settings.guild_id] = Server(self, engine, settings.guild_id)
        add_commands(self.tree)

    # ---------- servers ----------
    def open(self, guild_id):
        """The Server for a Discord server, starting it up if this is the first we've heard of it."""
        if guild_id not in self.servers:
            folder = Path(self.settings.data_dir) / "servers"
            folder.mkdir(exist_ok=True)
            server = Server(self, Engine(folder / f"{int(guild_id)}.db"), guild_id)
            self.servers[guild_id] = server
            server.start()
        return self.servers[guild_id]

    async def _arrive(self, guild, new=False):
        """One server's trouble must not stop the others from starting."""
        try:
            server = self.open(guild.id)
            await server.ready()
            if new:
                await server.welcome()
        except Exception:
            log.exception("couldn't start server %s", guild.id)

    def tick(self):
        for server in list(self.servers.values()):
            try:
                server.tick()
            except Exception:
                log.exception("the second's work failed for server %s", server.guild_id)

    def find(self, guild_id):
        """For the website: a server the bot is in, by its ID as text."""
        return self.servers.get(int(guild_id)) if str(guild_id).isdecimal() else None

    def invite(self):
        return discord.utils.oauth_url(self.settings.client_id, permissions=PERMISSIONS, scopes=("bot", "applications.commands"))

    # ---------- events ----------
    async def setup_hook(self):
        self.home.start()
        for job in (self._status(), self._sync_commands()):
            self.jobs.add(asyncio.create_task(job))

    async def _sync_commands(self):
        """In the background, since Discord can make this wait a minute and the bot shouldn't be offline meanwhile."""
        try:
            await self.tree.sync()
            # This one also clears the copies made back when the bot was for a single server.
            await self.tree.sync(guild=discord.Object(self.settings.guild_id))
        except discord.HTTPException as error:
            log.error("Couldn't update the slash commands: %s", error)

    async def on_ready(self):
        self._found()
        log.info("Signed in to Discord as %s, in %s servers", self.user, len(self.guilds))
        if not self.home.guild:
            log.error("The bot isn't in server %s. Invite it, then restart.", self.settings.guild_id)
        self.shown_status = ""  # a new connection starts without one
        self.news.set()
        flags = self.application.flags
        if not (flags.gateway_message_content or flags.gateway_message_content_limited):
            log.warning("Match transcripts won't include what players type until Message Content Intent is on: "
                        "Discord developer portal > your app > Bot.")
        if not RANK_EMOJI:
            await self._rank_emoji()
        if not EMOJI:
            await self._icon_emoji()
        for guild in self.guilds:
            await self._arrive(guild)
        try:
            await news.post(self.home)
        except Exception:
            log.exception("couldn't post what's new")
        try:
            if self.copilot:
                await self.copilot.post_news()
        except Exception:
            log.exception("couldn't post what's new in Replay Copilot")

    async def _rank_emoji(self):
        """Give the bot its own rank emoji. They belong to the bot, so they take no server emoji slots."""
        try:
            have = {x.name: x for x in await self.fetch_application_emojis()}
            for path in sorted(RANK_ICONS.glob("*.png")):
                name = f"rank_{path.stem}"
                found = have.get(name) or await self.create_application_emoji(name=name, image=path.read_bytes())
                RANK_EMOJI[path.stem] = str(found)
        except discord.HTTPException as error:
            log.warning("Couldn't set up the rank emoji, so ranks show as text: %s", error)

    async def _icon_emoji(self):
        """The same for the icons in messages."""
        try:
            have = {x.name: x for x in await self.fetch_application_emojis()}
            for name, (which, path) in pictures().items():
                EMOJI[which] = str(have.get(name) or await self.create_application_emoji(name=name, image=path.read_bytes()))
        except discord.HTTPException as error:
            log.warning("Couldn't set up all the message icons, so plain emoji stand in: %s", error)

    async def on_disconnect(self):
        if not self.lost and not self.is_closed():
            self.lost = time.monotonic()
            log.warning("Lost the connection to Discord. Reconnecting.")

    def _found(self):
        if self.lost:
            log.info("Connected to Discord again after %s seconds.", round(time.monotonic() - self.lost))
            self.news.set()  # a status update may have been missed
        self.lost = 0

    async def on_resumed(self):
        self._found()

    async def on_guild_join(self, guild):
        log.info("Added to server %s", guild.id)
        await self._arrive(guild, new=True)

    async def on_guild_available(self, guild):  # back after a Discord outage, perhaps one from before we started
        if self.is_ready() and guild.id not in self.servers:
            await self._arrive(guild)

    async def on_guild_remove(self, guild):
        """Its data is kept, in case the bot is added again."""
        log.info("Removed from server %s", guild.id)
        server = self.servers.get(guild.id)
        if server and not server.home:
            del self.servers[guild.id]
            await server.stop()

    async def on_message(self, message):
        if message.guild and (server := self.servers.get(message.guild.id)):
            await server.message(message)

    async def on_voice_state_update(self, member, before, after):
        if server := self.servers.get(member.guild.id):
            server.voice(member, before, after)

    async def on_app_command_completion(self, interaction, command):
        log.info("%s used /%s", interaction.user, command.qualified_name)
        # Private replies never reach on_message, but they still push the panel up for that person.
        if server := self.servers.get(interaction.guild_id):
            server.sink(interaction.channel_id, True)

    async def on_interaction(self, interaction):
        if server := self.servers.get(interaction.guild_id):
            return await server.pressed(interaction)
        parts = (interaction.data or {}).get("custom_id", "").split(":")
        if interaction.guild_id is None and parts[:2] == ["iq", "stay"] and len(parts) == 5:  # in a DM, the button says which server it's for
            if server := self.servers.get(int(parts[4])):
                log.info("%s pressed %s in a DM", interaction.user, " ".join(parts[1:4]))
                await server.answer_check(interaction, int(parts[2]), parts[3] == "yes")

    async def close(self):
        for job in self.jobs:
            job.cancel()
        await super().close()
        for server in list(self.servers.values()):
            await server.stop()

    # ---------- status ----------
    def live_text(self):
        """Who's queueing and what's being played, or nothing if it's quiet."""
        engines, parts = [s.engine for s in self.servers.values()], []
        if len(engines) == 1:
            queues = [engines[0].queue_view(q) for q in engines[0].queues()]
            parts = [f"{q['name']} {len(q['players'])}/{q['size']}" for q in queues if q["players"]]
        elif waiting := sum(e._one("SELECT COUNT(DISTINCT user_id) n FROM entries")["n"] for e in engines):
            parts = [f"{waiting} in queue"]  # one server's queues mean nothing in another
        playing = sum(len(e.active_matches()) for e in engines)
        if playing:
            parts.append(f"{playing} match{'es' if playing > 1 else ''} on")
        return " · ".join(parts)

    def played(self, days=None):
        return sum(s.engine.matches_played(days) for s in self.servers.values())

    def played_text(self):
        """Every match so far, and the past day's. It's worked out each turn, so the day's count drops as matches age."""
        total, day = self.played(), self.played(days=1)
        return f"🏁 {total:,} match{'es' if total != 1 else ''} played" + (f" · {day:,} in past 24h" if day else "") if total else ""

    def status_lines(self):
        """What the line under the bot's name takes turns saying, with the website after each."""
        lines = [self.status_live or "Queues are open · /join"]
        engines = [s.engine for s in self.servers.values()]
        if played := self.played_text():
            lines.append(played)
        if len(engines) == 1:
            for q in engines[0].queues():
                top = engines[0].leaderboard(q["id"], limit=1)
                if top:
                    lines.append(f"👑 {top[0]['name']} leads {q['name']} · {top[0]['mmr']} MMR")
        else:
            lines.append(f"🎮 Running queues in {len(engines)} servers")
        host = urlparse(self.settings.public_url).hostname
        return [x[:128] for line in lines for x in ((line, f"🌐 {host}") if self.home.link("/") else (line,))]

    async def show_status(self):
        """Say what just changed, if anything, until the next turn.

        The turns never start over, or a busy queue would keep the later lines from ever showing.
        """
        live, played, news = self.live_text(), self.played(), ""
        if live != self.status_live:  # somebody joined or a match began
            self.status_live, news = live, live or "Queues are open · /join"
        if played != self.status_played:  # a match ended
            news = self.played_text() if self.status_played is not None else news
            self.status_played = played
        if news:
            self.status_news, self.status_news_turn = news, self.status_turn
        elif self.status_news and self.status_turn != self.status_news_turn:
            self.status_news = ""
        lines = self.status_lines()
        text = self.status_news or lines[self.status_turn % len(lines)]
        if text != self.shown_status and self.ws:
            await self.change_presence(activity=discord.CustomActivity(text))
            self.shown_status = text

    async def _status(self):
        await self.wait_until_ready()
        turn = time.monotonic() + ROTATE_EVERY
        while True:
            try:
                await asyncio.wait_for(self.news.wait(), max(0, turn - time.monotonic()))
            except TimeoutError:
                self.status_turn += 1
                turn = time.monotonic() + ROTATE_EVERY
            self.news.clear()
            try:
                await self.show_status()
            except (ConnectionError, discord.ConnectionClosed):
                log.info("Discord dropped during a status update. It goes out after reconnecting.")  # _found() asks for it
            except Exception:
                log.exception("couldn't update the status")
            await asyncio.sleep(STATUS_EVERY)  # Discord limits how often this can change

def met_text(matchups, least=2):
    """Best and worst teammate, easiest and toughest opponent, from at least this many matches together."""
    for key, names in (("with", ("Best teammate", "Worst teammate")), ("vs", ("Easiest opponent", "Toughest opponent"))):
        rate = lambda x: x[key]["wins"] / x[key]["games"]
        known = [x for x in matchups if x[key]["games"] >= least]
        if len(known) > 1 and max(map(rate, known)) > min(map(rate, known)):
            for name, x in zip(names, (max(known, key=lambda x: (rate(x), x[key]["games"])),
                                       min(known, key=lambda x: (rate(x), -x[key]["games"])))):
                yield name, x, x[key]["wins"], x[key]["losses"]


def add_commands(tree):
    """Everything below runs for whichever server the command was used in: bot is its Server and e its database."""
    bot, e = Current(HERE.get), Current(lambda: HERE.get().engine)
    staff = app_commands.check(lambda i: bot.is_staff(i.user))
    Choice = app_commands.Choice

    team_choices = [Choice(name=v, value=k) for k, v in METHODS.items()] + [
        Choice(name="Players vote: captains or random", value="vote")]
    mmr_choices = [Choice(name="On, with a button to disable it", value="vote"), Choice(name="Always on", value="on"),
                   Choice(name="Always off", value="off")]
    series_choices = [Choice(name="Single game" if n == 1 else f"Best of {n}", value=n) for n in (1, 3, 5, 7)]
    about = {"team_size": "Players per team", "teams": "How teams are made", "mmr": "Whether matches change MMR", "best_of": "Games in each series",
             "lobby": "Voice channel to suggest before a match. Players in any voice channel count",
             "results": "Text channel for results (the queue's channel if left out)",
             "general": "Where players go afterwards if the room they came from is gone (the lobby if left out)"}

    async def queue_names(_, current):
        return [Choice(name=q["name"], value=q["id"]) for q in e.queues() if current.lower() in q["name"].lower()][:25]

    def pick_queue(interaction, queue):
        """The queue given, else the one posted in this channel, else the only one."""
        if queue is not None:
            return e.queue(queue)
        queues = e.queues()
        here = [q for q in queues if q["channel_id"] == str(interaction.channel_id)]
        if here or len(queues) == 1:
            return (here or queues)[0]
        raise QueueError("Choose which queue you mean.")

    async def say(interaction, text=None, embed=None, private=True, view=None):
        extra = {k: v for k, v in (("embed", embed), ("view", view)) if v}
        await interaction.response.send_message(text, ephemeral=private, allowed_mentions=NO_PINGS, **extra)

    def describe(q):
        """A queue's settings."""
        c = q["config"]
        place = lambda cid: f"<#{cid}>" if cid else "not set"
        on = lambda key: "on" if c[key] else "off"
        embed = discord.Embed(title=f"{icon('cog')} {q['name']} settings", color=INFO)
        embed.set_thumbnail(url=badge(bot.link, c["team_size"]))
        for name, lines in {
            f"{icon('swords')} Matches": {
                "Teams": f"{c['team_size']}v{c['team_size']}, {METHODS.get(c['team_mode'], 'Players vote')}",
                "Series": f"best of {c['best_of']}",
                "Maps": f"{', '.join(map(esc, c['maps'])) or 'none'} ({MAPS[c['map_mode']]})",
                "Lobby name and password": on("lobby_details"),
                "No votes": f"admins are pinged after {duration(c['match_timeout_seconds'])}"},
            f"{icon('check')} Joining": {
                "Ready-up": f"{c['ready_seconds']} seconds" if c["ready_seconds"] else "off",
                "Dodging": f"{duration(c['dodge_ban_seconds'])} ban at {c['dodge_limit']} in a week" if c["dodge_ban_seconds"] else "no bans",
                "Roles needed": " or ".join(f"<@&{r}>" for r in c["required_roles"]) or "none"},
            f"{icon('chart')} MMR": {
                "MMR": dict(vote="On, players can disable it during the team vote", on="Always on", off="Always off")[c["mmr_mode"]],
                "MMR per win": f"{c['mmr_change']}" + (", always the same" if c["mmr_static"] else f", variance {c['mmr_variance'] or 'automatic'}"),
                "Starting MMR": f"{c['start_mmr']}, lowest {c['mmr_floor']}",
                "Stats": esc(e.ladder_name(e.queue(q["id"])["ladder"]))},
            f"{icon('voice')} Channels": {
                "Lobby": f"{place(c['lobby_channel_id'])} (any voice channel counts), waiting up to {c['gather_seconds'] // 60} min",
                "Return to": f"the room they came from, or {place(c['return_channel_id'] or c['lobby_channel_id'])}",
                "Results in": place(c["results_channel_id"] or q["channel_id"])},
            f"{icon('bell')} Pings": {
                "Role": (f"<@&{c['ping_role_id']}> " + (f"when {c['ping_left']} or fewer are missing, for subs, and with `/need`"
                                                      if c["ping_left"] else "for subs and with `/need`")) if c["ping_role_id"] else "not set",
                "Posted in": place(c["ping_channel_id"] or q["channel_id"])},
            f"{icon('film')} After a match": {
                "Replays": on("replays"), "Scoreboard screenshots": on("scoreboards"), "Win streak posts": on("streaks")},
        }.items():
            embed.add_field(name=name, inline=False, value="\n".join(f"**{k}:** {v}" for k, v in lines.items())[:1024])
        return embed

    staff_result = add_staff_commands(tree, bot, e, named, esc, queue_names, pick_queue, duration)

    @tree.command(description="Join a queue")
    @app_commands.autocomplete(queue=queue_names)
    async def join(interaction: discord.Interaction, queue: int | None = None):
        q = pick_queue(interaction, queue)
        bot.remember(interaction.user)
        await bot.check_roles(q["id"], interaction.user.id)
        await say(interaction, bot.joined(e.join(q["id"], interaction.user.id), q["id"]))

    @tree.command(description="Leave a queue")
    @app_commands.autocomplete(queue=queue_names)
    async def leave(interaction: discord.Interaction, queue: int | None = None):
        q = pick_queue(interaction, queue)
        e.leave(q["id"], interaction.user.id)
        await say(interaction, f"You left {esc(q['name'])}.")

    @tree.command(description="Show the leaderboard")
    @app_commands.autocomplete(queue=queue_names)
    async def leaderboard(interaction: discord.Interaction, queue: int | None = None):
        q = pick_queue(interaction, queue)
        await say(interaction, private=False, **bot.board(q))

    @tree.command(description="Show a player's stats")
    async def stats(interaction: discord.Interaction, player: discord.Member | None = None):
        who = player or interaction.user
        bot.remember(who)
        p = e.profile(who.id)
        embed = discord.Embed(title=real_name(e, who) + (f" · {p['ign']}" if p["ign"] else ""), color=INFO,
                              url=bot.link(f"/player/{who.id}"),
                              description=None if p["queues"] else "No matches played yet.")
        for q in p["queues"]:
            embed.add_field(name=q["name"], value=f"{rank_text(q)} **{q['mmr']} MMR**\n{icon('up') + ' ' + climb_text(q['climb']) + chr(10) if q['climb'] else ''}Record: **{q['wins']}-{q['losses']}"
                            f"{'-' + str(q['ties']) if q['ties'] else ''}** ({q['win_rate']}%)\nPeak: **{q['peak']}**\nSigma: **{q['sigma']}**"
                            + (f"\nMVPs: **{q['mvps']}** {icon('mvp')}" if q["mvps"] else ""))
        if p["queues"]:
            embed.set_footer(text="Sigma is how unsure the bot is of your MMR. It starts at 167 and drops towards 50 as you play.")
        met = [f"{label}: {named(x)} {w}-{l}" for q in p["queues"][:1] for label, x, w, l in met_text(q["matchups"])]
        if met:
            embed.add_field(name=f"{icon('swords')} {p['queues'][0]['name']} matchups", value="\n".join(met), inline=False)
        if p["avatar"]:
            embed.set_thumbnail(url=p["avatar"])
        await say(interaction, embed=embed, private=False)

    @tree.command(description="Compare two players")
    async def compare(interaction: discord.Interaction, player: discord.Member, other: discord.Member | None = None):
        pair = [player, other] if other else [interaction.user, player]
        for who in pair:
            bot.remember(who)
        c = e.compare(pair[0].id, pair[1].id)
        embed = discord.Embed(title=f"{icon('swords')} " + " vs ".join(esc(p["name"]) for p in c["players"]), color=INFO)
        for p in c["players"]:
            embed.add_field(name=p["name"], value="\n".join(
                f"**{esc(q['name'])}**\n{rank_mark(q)}{q['mmr']} MMR · {q['wins']}-{q['losses']} ({q['win_rate']}%)"
                for q in p["queues"]) or "No matches yet")
        same, against = c["together"], c["against"]
        embed.add_field(name="Between them", inline=False, value=(
            f"Same team: **{same['wins']} wins** from {same['games']}\n"
            f"Against each other: **{against['wins'][0]}-{against['wins'][1]}** from {against['games']}"))
        await say(interaction, embed=embed, private=False)

    @tree.command(name="transcript", description="Read what was said in a match channel")
    @app_commands.describe(match="Match number. Leave out for your latest match")
    async def show_transcript(interaction: discord.Interaction, match: int | None = None):
        if match is None:
            latest = e.history(uid=interaction.user.id, limit=1)
            if not latest:
                raise QueueError("You haven't finished a match yet.")
            match = latest[0]["id"]
        await interaction.response.send_message(**bot.transcript_reply(match), ephemeral=True)

    @tree.command(name="help", description="See what you can do with this bot")
    async def show_help(interaction: discord.Interaction):
        kinds = {"Queue": ("join", "leave", "need", "party"), "Stats": ("stats", "compare", "leaderboard", "serverstats", "transcript", "ign")}
        player, admin = {k: [] for k in (*kinds, "Everything else")}, {}
        own = tree.get_commands(guild=interaction.guild) if bot.home else []
        for c in sorted([*tree.get_commands(), *own], key=lambda c: c.name):
            group = isinstance(c, app_commands.Group)
            for one in [x for x in c.walk_commands() if not isinstance(x, app_commands.Group)] if group else [c]:
                text = one.description.removeprefix("Staff: ")
                line = f"`/{one.qualified_name}` {text[0].upper()}{text[1:]}"
                if one.description.startswith("Staff: "):
                    admin.setdefault(f"/{c.name}" if group else "General", []).append(line)
                else:
                    player[next((k for k, names in kinds.items() if c.name in names), "Everything else")].append(line)
        blocks = lambda found: [f"**{name}**\n" + "\n".join(lines) for name, lines in found.items() if lines]
        embeds = [discord.Embed(title="Commands", color=INFO, description="\n\n".join(blocks(player)))]
        if bot.is_staff(interaction.user):
            left = blocks({"General": admin.pop("General", []), **admin})
            while left:  # an embed holds 4096 characters
                size = next((n for n in range(len(left), 0, -1) if len("\n\n".join(left[:n])) <= 3000), 1)
                embeds.append(discord.Embed(title="Staff commands" if len(embeds) == 1 else None, color=INFO,
                                            description="\n\n".join(left[:size])[:4096]))
                left = left[size:]
        await interaction.response.send_message(embeds=embeds[:1], ephemeral=True)
        for page in embeds[1:]:  # all of a message's embeds together may only hold 6000
            await interaction.followup.send(embed=page, ephemeral=True)

    @tree.command(description="See how a queue is set up")
    @app_commands.autocomplete(queue=queue_names)
    async def info(interaction: discord.Interaction, queue: int | None = None):
        await say(interaction, embed=describe(e.queue_view(pick_queue(interaction, queue))))

    @tree.command(description="Check the bot's connection")
    async def ping(interaction: discord.Interaction):
        await say(interaction, f"Pong. {bot.latency * 1000:.0f} ms to Discord.")

    @tree.command(description="Set your in-game name, shown to others in your matches. Leave it out to remove it")
    async def ign(interaction: discord.Interaction, name: app_commands.Range[str, 1, 32] | None = None):
        bot.remember(interaction.user)
        name = e.set_ign(interaction.user.id, name or "")
        await say(interaction, f"Your in-game name is **{esc(name)}**." if name else "In-game name removed.")

    @tree.command(description="Ask for more players in your queue")
    @app_commands.autocomplete(queue=queue_names)
    async def need(interaction: discord.Interaction, queue: int | None = None):
        await say(interaction, await bot.ask_players(pick_queue(interaction, queue)["id"], interaction.user.id))

    party = app_commands.Group(name="party", description="Queue with friends and stay on the same team")
    tree.add_command(party)

    @party.command(name="invite", description="Invite someone to your party")
    async def party_invite(interaction: discord.Interaction, player: discord.Member):
        if player.bot:
            raise QueueError("Bots can't join a party.")
        bot.remember(interaction.user)
        bot.remember(player)
        e.invite(interaction.user.id, player.id)
        view = discord.ui.View(timeout=None)
        view.add_item(button("Join party", f"iq:accept:{interaction.user.id}", discord.ButtonStyle.primary, emoji="🤝"))
        await interaction.response.send_message(
            f"{player.mention}, {esc(interaction.user.display_name)} invited you to their party. "
            "The invite lasts 10 minutes.", view=view,
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=[player]))

    @party.command(name="view", description="See who's in your party")
    async def party_view(interaction: discord.Interaction):
        bot.remember(interaction.user)
        members = e.party(interaction.user.id)
        await say(interaction, f"Your party: {bot.names(members)}." if len(members) > 1
                  else "You're not in a party. Start one with `/party invite`.")

    @party.command(name="leave", description="Leave your party")
    async def party_leave(interaction: discord.Interaction):
        e.leave_party(interaction.user.id)
        await say(interaction, "You left the party.")

    @tree.command(description="Get the web portal link")
    async def portal(interaction: discord.Interaction):
        await say(interaction, bot.link() or "The portal isn't on a public web address yet.")

    @tree.command(description="Staff: post buttons here for people to choose their MMR range and queue pings")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.default_permissions(manage_guild=True)
    async def rankroles(interaction: discord.Interaction):
        bot.remember(interaction.user)
        await interaction.response.defer(ephemeral=True)
        try:
            await medals.post(bot, interaction.channel)
        except discord.Forbidden:
            text = ("I'm missing a permission. I need Manage Roles, plus Send Messages, Embed Links "
                    "and Read Message History in this channel. Then run this again.")
        else:
            text = "Done. Run this again after changing a queue's ping role, to update the buttons."
        await interaction.followup.send(text, ephemeral=True)

    @tree.command(description="Staff: fill a queue with test players who play along with you")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def testfill(interaction: discord.Interaction, queue: int | None = None):
        q = pick_queue(interaction, queue)
        bot.remember(interaction.user)
        uid = str(interaction.user.id)
        with e.tx():
            if uid not in [x["user_id"] for x in e.entries(q["id"])]:
                e.join(q["id"], uid)
            count = bot.dummies.fill_test(q["id"]) if uid in [x["user_id"] for x in e.entries(q["id"])] else 0
        await say(interaction, f"Added {count} test players. They ready up, draft, count as being in voice and "
                  "copy your vote. Run `/testclear` when you're done to undo the rating changes.")

    @tree.command(description="Staff: undo every match played with test players")
    @staff
    async def testclear(interaction: discord.Interaction):
        bot.remember(interaction.user)
        count = e.remove_players(TEST_IDS, interaction.user.id)
        await say(interaction, f"Test matches undone: {count}. Ratings are back to what they were.")

    @tree.command(description="Staff: create a queue in this channel")
    @staff
    @app_commands.describe(**about, ping_role="Role to ping when a match needs a sub, or with /need")
    @app_commands.choices(teams=team_choices, mmr=mmr_choices, best_of=series_choices)
    async def setup(interaction: discord.Interaction, name: str, team_size: app_commands.Range[int, 1, 8],
                    lobby: discord.VoiceChannel, general: discord.VoiceChannel | None = None,
                    results: discord.TextChannel | None = None, teams: str = "vote", mmr: str = "vote",
                    best_of: int = 3, ping_role: discord.Role | None = None):
        bot.remember(interaction.user)
        if ping_role and ping_role.is_default():
            raise QueueError("Choose a role other than everyone.")
        lacking = bot.missing(interaction.channel)
        e.create_queue(name, {"team_size": team_size, "team_mode": teams, "mmr_mode": mmr, "best_of": best_of,
                              "lobby_channel_id": lobby.id, "return_channel_id": general.id if general else "",
                              "results_channel_id": results.id if results else "",
                              "ping_role_id": ping_role.id if ping_role else ""},
                       interaction.user.id, interaction.channel_id)
        await say(interaction, f"Created. Players are moved from any voice channel and back to it afterwards, "
                  f"or to {(general or lobby).mention} if it's gone. Change this any time with `/settings`."
                  + (f"\n\n⚠️ **I'm missing permissions, so this won't fully work yet:** {', '.join(lacking)}. Give them to my role "
                     "in Server Settings > Roles, or in this channel's own settings." if lacking else ""))

    @tree.command(description="Staff: change a queue. Leave out anything you want to keep")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.describe(**about, ready_seconds="Time to press Ready when a match is found. 0 skips ready-up",
                           wait_minutes="How long to wait for everyone to join voice before starting anyway",
                           admin_ping_minutes="How long after a match starts to ping admins if nobody has voted",
                           dodge_limit="Dodges within a week that lead to a ban",
                           dodge_ban_minutes="How long that ban lasts. 0 turns warnings and bans off",
                           ping_role="Role to ping when a match needs a sub, a queue is nearly full, or for /need",
                           name="New name for the queue", lobby_details="Give each match a game lobby name and password",
                           ping_channel="Where to ping that role. Without one, it's the channel with the join button",
                           ping_left="Ping it when this many players are missing. 0 turns that off")
    @app_commands.choices(teams=team_choices, mmr=mmr_choices, best_of=series_choices)
    async def settings(interaction: discord.Interaction, queue: int,
                       team_size: app_commands.Range[int, 1, 8] | None = None, teams: str | None = None,
                       mmr: str | None = None, best_of: int | None = None, lobby: discord.VoiceChannel | None = None,
                       general: discord.VoiceChannel | None = None, results: discord.TextChannel | None = None,
                       ready_seconds: app_commands.Range[int, 0, 3600] | None = None,
                       wait_minutes: app_commands.Range[int, 1, 120] | None = None,
                       admin_ping_minutes: app_commands.Range[int, 5, 1440] | None = None,
                       dodge_limit: app_commands.Range[int, 1, 20] | None = None,
                       dodge_ban_minutes: app_commands.Range[int, 0, 43200] | None = None,
                       ping_role: discord.Role | None = None, ping_channel: discord.TextChannel | None = None,
                       ping_left: app_commands.Range[int, 0, 15] | None = None,
                       name: app_commands.Range[str, 1, 50] | None = None, lobby_details: bool | None = None):
        bot.remember(interaction.user)
        if ping_role and ping_role.is_default():
            raise QueueError("Choose a role other than everyone.")
        given = {"team_size": team_size, "team_mode": teams, "mmr_mode": mmr, "best_of": best_of, "ready_seconds": ready_seconds,
                 "lobby_channel_id": lobby and lobby.id, "return_channel_id": general and general.id,
                 "results_channel_id": results and results.id,
                 "gather_seconds": wait_minutes and wait_minutes * 60,
                 "match_timeout_seconds": admin_ping_minutes and admin_ping_minutes * 60, "dodge_limit": dodge_limit,
                 "ping_role_id": ping_role and ping_role.id,
                 "ping_channel_id": ping_channel and ping_channel.id, "ping_left": ping_left,
                 "lobby_details": lobby_details,
                 "dodge_ban_seconds": None if dodge_ban_minutes is None else dodge_ban_minutes * 60}
        changes = {k: v for k, v in given.items() if v is not None}
        if changes or name:
            e.update_queue(queue, interaction.user.id, name=name, config=changes)
        q = e.queue_view(e.queue(queue))
        await say(interaction, embed=describe(q).set_footer(
            text="Applies from the next match." if changes or name else "Nothing changed."))

    @tree.command(description="Staff: choose the role to ping when a match needs an admin to settle it")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.default_permissions(manage_guild=True)
    async def adminping(interaction: discord.Interaction, role: discord.Role):
        bot.remember(interaction.user)
        if role.is_default():
            raise QueueError("Choose a role other than everyone.")
        e.set_meta("admin_role", role.id)
        e.audit(interaction.user.id, f"set the admin ping role to {role.name}")
        note = "" if role.mentionable else (" Discord won't let me notify that role yet, so I'll ping the server owner too. "
                                            "Turn on **Allow anyone to @mention this role** in its settings to fix that.")
        await say(interaction, f"I'll ping {role.mention} when a match has no votes or a tie. They can settle those "
                  f"matches with a button.{note}")

    @tree.command(description="Staff: stop people joining a queue")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def lock(interaction: discord.Interaction, queue: int | None = None):
        q = pick_queue(interaction, queue)
        e.set_locked(q["id"], True, interaction.user.id)
        await say(interaction, f"{esc(q['name'])} is locked. Anyone already in it stays.")

    @tree.command(description="Staff: let people join a queue again")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def unlock(interaction: discord.Interaction, queue: int | None = None):
        q = pick_queue(interaction, queue)
        e.set_locked(q["id"], False, interaction.user.id)
        await say(interaction, f"{esc(q['name'])} is open.")

    @tree.command(description="Staff: start a match with everyone in your voice channel")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def startfromvc(interaction: discord.Interaction, queue: int | None = None):
        q = pick_queue(interaction, queue)
        room = next((c for c in bot.guild.voice_channels if interaction.user.id in c.voice_states), None)
        if not room:
            raise QueueError("Join a voice channel first.")
        await interaction.response.defer(ephemeral=True)
        people = [m for m in await bot._lookup([{"id": str(u)} for u in room.voice_states]) if not m.bot]
        for person in people:
            bot.remember(person)
        mid = e.start_with(q["id"], [p.id for p in people], interaction.user.id)
        await interaction.followup.send(f"Match #{mid} started.", ephemeral=True)

    @tree.command(description="Staff: skip what a match is waiting for, like ready-up, a vote or voice")
    @staff
    async def forcestart(interaction: discord.Interaction, match: int):
        bot.remember(interaction.user)
        e.force(match, interaction.user.id)
        await say(interaction, f"Match #{match} moved on.")

    @tree.command(description="Staff: cancel a match, or void a finished one")
    @staff
    async def cancel(interaction: discord.Interaction, match: int):
        await staff_result(interaction, match, None)

    @tree.command(description="Staff: set or remove a player's in-game name")
    @staff
    async def setign(interaction: discord.Interaction, player: discord.Member,
                     name: app_commands.Range[str, 1, 32] | None = None):
        bot.remember(player)
        name = e.set_ign(player.id, name or "")
        await say(interaction, f"{player.mention} is now **{esc(name)}** in game." if name else "In-game name removed.")

    @tree.command(description="Show how busy the server has been this month")
    async def serverstats(interaction: discord.Interaction):
        a = e.activity(30)
        embed = discord.Embed(title=f"{icon('chart')} Last 30 days", color=INFO,
                              description=f"**{len(a['matches'])}** match{'' if len(a['matches']) == 1 else 'es'} · **{a['players']}** players")
        counts = [(q["name"], sum(m[0] == q["id"] for m in a["matches"])) for q in a["queues"]]
        if any(n for _, n in counts):
            embed.add_field(name="Matches by queue", value="\n".join(f"{esc(name)}: **{n}**" for name, n in counts if n)[:1024])
        if a["active"]:
            embed.add_field(name="Most active", value="\n".join(
                f"{named(p)}: {p['games']}" for p in a["active"][:5]))
        await say(interaction, embed=embed, private=False)

    @tree.command(description="Staff: see who can't queue")
    @staff
    async def banlist(interaction: discord.Interaction):
        lines = [f"{bot._named(b['id'])} until <t:{int(b['banned_until'])}:f>\n{esc(b['ban_reason'])}" for b in e.bans()[:25]]
        await say(interaction, embed=discord.Embed(title=f"{icon('lock')} Can't queue", color=INFO,
                                                   description="\n\n".join(lines)[:4000] or "Nobody is banned."))

    @tree.command(description="Staff: see the latest staff actions")
    @staff
    async def logs(interaction: discord.Interaction):
        lines = [f"<t:{int(a['at'])}:R> **{esc(a['actor'])}** {esc(a['action'])}" for a in e.audit_log(15)]
        await say(interaction, embed=discord.Embed(title=f"{icon('cog')} Staff log", color=INFO,
                                                   description="\n".join(lines) or "Nothing yet."))

    maps = app_commands.Group(name="map", description="Maps a queue can use")
    tree.add_command(maps)

    async def change_maps(interaction, queue, names, mode=None):
        bot.remember(interaction.user)
        mode = mode or json.loads(e.queue(queue)["config"])["map_mode"]
        e.update_queue(queue, interaction.user.id, config={"maps": names, "map_mode": mode if names else "none"})
        c = e.queue_view(e.queue(queue))["config"]
        await say(interaction, f"Maps: {', '.join(map(esc, c['maps'])) or 'none'} ({MAPS[c['map_mode']]})."[:2000])

    def maps_of(queue):
        return json.loads(e.queue(queue)["config"])["maps"]

    @maps.command(name="add", description="Staff: add maps to a queue, separated by commas")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def map_add(interaction: discord.Interaction, queue: int, names: str):
        await change_maps(interaction, queue, maps_of(queue) + names.split(","))

    @maps.command(name="remove", description="Staff: remove a map from a queue")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def map_remove(interaction: discord.Interaction, queue: int, name: str):
        left = [m for m in maps_of(queue) if m.lower() != name.strip().lower()]
        if len(left) == len(maps_of(queue)):
            raise QueueError("That map isn't on the list.")
        await change_maps(interaction, queue, left)

    @maps.command(name="selection", description="Staff: choose how the map is picked")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.choices(mode=[Choice(name="No map", value="none"), Choice(name="Random", value="random"),
                                Choice(name="Players vote", value="vote")])
    async def map_selection(interaction: discord.Interaction, queue: int, mode: str):
        if mode != "none" and not maps_of(queue):
            raise QueueError("Add some maps first with /map add.")
        await change_maps(interaction, queue, maps_of(queue), mode)

    def confirmed(queue, name):
        q = e.queue(queue)
        if name.strip().lower() != q["name"].lower():
            raise QueueError(f"To confirm, type the queue's name: {q['name']}")
        return q

    @tree.command(description="Staff: start a new season. Everyone keeps their MMR but records start over")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.describe(confirm="Type the queue's name")
    async def newseason(interaction: discord.Interaction, queue: int, confirm: str):
        q = confirmed(queue, confirm)
        bot.remember(interaction.user)
        e.new_season(queue, interaction.user.id)
        await say(interaction, f"Season {q['season'] + 1} of {esc(q['name'])} has started. "
                  f"Season {q['season']}'s wrap-up goes in <#{bot.season_channel(q['id'])}>.")

    @tree.command(description="Staff: see how this season's wrap-up looks so far, just for you")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def seasonpreview(interaction: discord.Interaction, queue: int | None = None):
        q = pick_queue(interaction, queue)
        shown = bot.season_message(q["id"], q["season"])
        if not shown:
            raise QueueError("Nobody has finished a match this season.")
        await say(interaction, embed=shown["embed"])

    @tree.command(description="Staff: delete a queue and its leaderboard. Match history stays")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    @app_commands.describe(confirm="Type the queue's name")
    async def endqueue(interaction: discord.Interaction, queue: int, confirm: str):
        q = confirmed(queue, confirm)
        bot.remember(interaction.user)
        e.archive_queue(queue, interaction.user.id)
        await say(interaction, f"{esc(q['name'])} is deleted.")

    @tree.command(description="Staff: add a player to a queue")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def queueadd(interaction: discord.Interaction, player: discord.Member, queue: int | None = None):
        q = pick_queue(interaction, queue)
        if player.bot:
            raise QueueError("Bots can't queue.")
        bot.remember(interaction.user)
        bot.remember(player)
        e.add_player(q["id"], player.id, interaction.user.id)
        await say(interaction, f"Added {player.mention} to {esc(q['name'])}.")

    @tree.command(description="Staff: take a player out of a queue")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def queueremove(interaction: discord.Interaction, player: discord.Member, queue: int | None = None):
        q = pick_queue(interaction, queue)
        bot.remember(interaction.user)
        e.kick(q["id"], player.id, interaction.user.id)
        await say(interaction, f"Took {player.mention} out of {esc(q['name'])}.")

    @tree.command(description="Staff: empty a queue")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def queueclear(interaction: discord.Interaction, queue: int | None = None):
        q = pick_queue(interaction, queue)
        bot.remember(interaction.user)
        e.clear_queue(q["id"], interaction.user.id)
        await say(interaction, f"{esc(q['name'])} is empty.")

    @tree.command(description="Staff: set a player's MMR")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def setmmr(interaction: discord.Interaction, player: discord.Member,
                     mmr: app_commands.Range[int, -100000, 100000], queue: int | None = None):
        q = pick_queue(interaction, queue)
        bot.remember(interaction.user)
        bot.remember(player)
        e.set_mmr(q["id"], player.id, mmr, interaction.user.id)
        await say(interaction, f"{player.mention} is now {mmr} in {esc(q['name'])}.")

    @tree.command(description="Staff: post a queue's join panel in this channel")
    @staff
    @app_commands.autocomplete(queue=queue_names)
    async def post(interaction: discord.Interaction, queue: int):
        q = e.queue(queue)
        if q["channel_id"] == str(interaction.channel_id):
            bot._changed("repost", queue)
        else:
            e.update_queue(queue, interaction.user.id, channel_id=interaction.channel_id)
        await say(interaction, "Posting it here.")

    @tree.command(description="Staff: set, change or cancel a match result")
    @staff
    @app_commands.choices(outcome=[Choice(name="Blue Team won", value="0"), Choice(name="Orange Team won", value="1"),
                                   Choice(name="Tie", value="-1"), Choice(name="Cancel match", value="none")])
    async def result(interaction: discord.Interaction, match: int, outcome: str):
        await staff_result(interaction, match, None if outcome == "none" else int(outcome))

    @tree.command(description="Staff: swap a player in a running match")
    @staff
    async def sub(interaction: discord.Interaction, match: int, out: discord.Member, new: discord.Member):
        bot.remember(interaction.user)
        bot.remember(new)
        e.substitute(match, out.id, new.id, interaction.user.id)
        await say(interaction, f"{new.mention} is in for {out.mention}.")

    @tree.command(description="Staff: stop a player from queueing")
    @staff
    async def queueban(interaction: discord.Interaction, player: discord.Member,
                       minutes: app_commands.Range[int, 1, 5000000], reason: str = "Banned by staff"):
        bot.remember(interaction.user)
        bot.remember(player)
        e.ban(player.id, minutes * 60, reason, interaction.user.id)
        await say(interaction, f"{player.mention} can't queue for {minutes} min.")

    @tree.command(description="Staff: lift a queue ban")
    @staff
    async def queueunban(interaction: discord.Interaction, player: discord.Member):
        bot.remember(interaction.user)
        bot.remember(player)
        e.unban(player.id, interaction.user.id)
        await say(interaction, f"{player.mention} can queue again.")
