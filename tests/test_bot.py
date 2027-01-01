"""Runs the Discord side against stand-ins that enforce discord.py's method signatures."""
import asyncio
import json
import re
import itertools
import random
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, create_autospec

import discord
import pytest

from inhouse import medals
from inhouse.bot import Bot, Server
from inhouse.engine import TEAMS, TIE, Engine
from inhouse.here import HERE

ids = itertools.count(1000)


def response(status):
    return SimpleNamespace(status=status, reason="x")


class Roles(dict):
    """Looked up by ID in tests, and a plain sequence of roles to the bot, as in Discord."""
    def __iter__(self):
        return iter(self.values())


class Guild:
    def __init__(self):
        self.channels, self.members, self.roles, self.name, self.owner_id = {}, {}, Roles(), "Test", 1
        self.default_role = MagicMock(spec=discord.Role)
        self.me = MagicMock(spec=discord.Member)
        self.home = self.add(discord.TextChannel, "queue")

    def add(self, kind, name):
        c = create_autospec(kind, instance=True)
        c.id, c.name, c.log, c.messages, c.voice_states = next(ids), name, [], {}, {}

        async def send(content=None, **kw):
            m = SimpleNamespace(id=next(ids))
            c.messages[m.id] = {"content": content, **kw}
            c.log.append(content)
            return m

        async def delete(**_):
            del self.channels[c.id]

        def partial(mid):
            async def edit(**kw):
                if mid not in c.messages:
                    raise discord.NotFound(response(404), "gone")
                c.messages[mid].update(kw)

            async def remove():
                if c.messages.pop(mid, None) is None:
                    raise discord.NotFound(response(404), "gone")
            return SimpleNamespace(edit=edit, delete=remove)

        async def history(limit):
            for i, m in reversed(list(c.messages.items())):
                bot = SimpleNamespace(id=99, display_name="Bot", bot=True)
                bot.display_avatar = SimpleNamespace(with_size=lambda _: SimpleNamespace(url=""))
                yield SimpleNamespace(
                    type=discord.MessageType.default, content=m["content"] or "", stickers=[],
                    embeds=[m["embed"]] if m.get("embed") else [], edited_at=None, created_at=datetime.fromtimestamp(i, UTC),
                    **{"author": bot, "attachments": [], **m.get("raw", {})})

        if kind is discord.TextChannel:
            c.send.side_effect = send
            c.get_partial_message.side_effect = partial
            c.history = history
        c.delete.side_effect = delete
        c.mention = f"<#{c.id}>"
        self.channels[c.id] = c
        return c

    @property
    def text_channels(self):
        return [c for c in self.channels.values() if isinstance(c, discord.TextChannel)]

    @property
    def voice_channels(self):
        return [c for c in self.channels.values() if isinstance(c, discord.VoiceChannel)]

    def get_channel(self, cid):
        return self.channels.get(cid)

    def get_role(self, rid):
        return self.roles.get(rid)

    def get_member(self, uid):
        return self.members.get(uid)

    async def fetch_member(self, uid):
        if uid not in self.members:
            raise discord.NotFound(response(404), "gone")
        return self.members[uid]


@pytest.fixture
def world(monkeypatch):
    guild = Guild()
    monkeypatch.setattr(Server, "guild", guild)
    real = discord.Guild
    text = create_autospec(real.create_text_channel, side_effect=lambda _, name, **kw: guild.add(discord.TextChannel, name))
    voice = create_autospec(real.create_voice_channel, side_effect=lambda _, name, **kw: guild.add(discord.VoiceChannel, name))
    guild.create_text_channel = lambda *a, **k: text(None, *a, **k)
    guild.create_voice_channel = lambda *a, **k: voice(None, *a, **k)
    def role(_, *, name, **kw):
        r = MagicMock(spec=discord.Role)
        r.id, r.name = next(ids), name
        guild.roles[r.id] = r
        return r
    category = create_autospec(real.create_category, side_effect=lambda _, name, **kw: guild.add(discord.CategoryChannel, name))
    make_role = create_autospec(real.create_role, side_effect=role)
    guild.create_category = lambda *a, **k: category(None, *a, **k)
    guild.create_role = lambda *a, **k: make_role(None, *a, **k)
    guild.made_text, guild.made_voice = text, voice
    return guild


def words(embed):
    """Everything an embed says."""
    return "\n".join([embed.title or "", embed.description or "", *(f"{f.name}\n{f.value}" for f in embed.fields)])


async def drain(bot):
    while bot.dirty:
        kind, ident = next(iter(bot.dirty))
        del bot.dirty[(kind, ident)]
        await bot.sync[kind](ident)
    for channel in bot.guild.channels.values() if isinstance(bot.guild.channels, dict) else bot.guild.channels:
        for m in getattr(channel, "messages", {}).values():  # phones show these as bare numbers
            assert not m.get("embed") or not re.search(r"<@\d", str(m["embed"].to_dict())), m["embed"].to_dict()


def connected(engine, url="http://p"):
    """The owner's server, with commands run as if used there."""
    server = Bot(engine, SimpleNamespace(guild_id=1, staff_roles=[], public_url=url, client_id="5")).home
    HERE.set(server)
    return server


def make_bot(world, players, engine=None):
    e = engine or Engine(rng=random.Random(2))
    bot = connected(e)
    for i in range(1, players + 1):
        e.upsert_user(i, f"P{i}")
        m = MagicMock(spec=discord.Member)
        m.id, m.roles, m.guild = i, [], SimpleNamespace(id=1)
        m.add_roles, m.remove_roles = AsyncMock(), AsyncMock()

        async def move_to(channel, uid=i):
            if not where(world, uid):
                raise discord.HTTPException(response(400), "not connected")
            connect(world, uid, channel)
        m.send = AsyncMock()
        m.move_to = AsyncMock(side_effect=move_to)
        world.members[i] = m
    return e, bot


def connect(world, uid, channel):
    for c in world.voice_channels:
        c.voice_states.pop(uid, None)
    if channel:
        channel.voice_states[uid] = object()


def where(world, uid):
    return next((c.name for c in world.voice_channels if uid in c.voice_states), None)


async def speak(bot, world, uid, channel):
    """A player joins (or leaves) voice, as Discord would report it."""
    connect(world, uid, channel)
    bot.voice(world.members[uid], SimpleNamespace(channel=None), SimpleNamespace(channel=channel or 1))
    await drain(bot)


def test_whole_evening_in_discord(world, monkeypatch):
    monkeypatch.setattr("inhouse.replay.parser", lambda: "rrrocket")  # as if it were installed

    async def go():
        real_sleep = asyncio.sleep
        monkeypatch.setattr("inhouse.bot.asyncio.sleep", lambda _: real_sleep(0))
        e, bot = make_bot(world, 5)
        lobby, general = world.add(discord.VoiceChannel, "Lobby"), world.add(discord.VoiceChannel, "General")
        fixed = [world.home, lobby, general]
        e.set_ranks([{"name": "All", "min_mmr": 0, "color": "#ffffff", "role_id": "77"}], "1")
        bot.dirty.clear()
        q = e.create_queue("Q", {"team_size": 2, "team_mode": "captains", "placements": 1, "lobby_channel_id": lobby.id,
                                 "return_channel_id": general.id}, "1", world.home.id)
        await drain(bot)
        assert len(world.home.messages) == 1  # the join panel

        # The queue pops: one text channel for everyone.
        for i in range(1, 5):
            bot._click(str(i), ["join", str(q)], {})
        await drain(bot)
        text = next(c for c in world.channels.values() if c.name == "match-1")
        assert text.log == ["<@1> <@2> <@3> <@4>"]
        for i in range(1, 5):
            bot._click(str(i), ["ready", "1"], {})
            await drain(bot)
        turn = e.draft_turn(e.match(1))
        blue, orange = json.loads(e.match(1)["data"])["captains"]
        named = f"👑 **Captains**\n🔵 Blue Team: <@{blue}>\n🟠 Orange Team: <@{orange}>"
        assert text.log[-1] == f"{named}\n\n<@{turn}>, you're a captain. You pick first."  # both captains are pinged
        shown = list(text.messages.values())[-1]
        assert f"**P{turn}** **is picking now.**" in shown["embed"].description
        assert [f.value.count("👑 **Captain**") for f in shown["embed"].fields[:2]] == [1, 1]
        bot._click(turn, ["pick", "1"], {"values": [next(p["user_id"] for p in e.players(1) if p["team"] is None)]})
        await drain(bot)

        # Teams are set: wait for everyone to be in voice, in any channel. No team channels yet.
        assert e.match(1)["phase"] == "gather"
        for i in (1, 2, 3):
            await speak(bot, world, i, lobby if i == 1 else general)
        assert e.match(1)["phase"] == "gather" and len(world.voice_channels) == 2
        panel = list(text.messages.values())[-1]["embed"].description
        assert "**Still missing:** **P4**" in panel and f"<#{lobby.id}>" in panel
        other = world.add(discord.VoiceChannel, "Some other room")
        fixed.append(other)
        await speak(bot, world, 4, other)

        # Everyone is there: two team channels, each player in their own.
        assert e.match(1)["phase"] == "live"
        teams = {p["user_id"]: p["team"] for p in e.players(1)}
        assert all(where(world, int(u)) == f"{TEAMS[t]} - #1" for u, t in teams.items())
        await speak(bot, world, 1, general)  # stepping out is allowed
        assert where(world, 1) == "General"

        # A vote edits the panel and never pings again.
        kept, pings, edits = len(text.messages), len(text.log), text.get_partial_message.call_count
        await speak(bot, world, 1, None)
        assert text.get_partial_message.call_count == edits  # nothing visible changed, so no edit
        bot._click("1", ["vote", "1", "winner", "0"], {})
        await drain(bot)
        assert len(text.log) == pings + 1 and len(text.messages) == kept  # the first vote tells everyone it's open
        assert "Voting closes" in list(text.messages.values())[-1]["embed"].description
        bot._click("2", ["vote", "1", "winner", "1"], {})
        bot._click("2", ["vote", "1", "winner", "1"], {})
        await drain(bot)
        assert len(text.log) == pings + 1  # later votes only edit the panel

        # Staff swap: the new player gets access and is moved; the old one goes back.
        connect(world, 5, lobby)
        e.substitute(1, 4, 5, "1")
        await drain(bot)
        text.edit.assert_awaited()
        assert where(world, 5) == f"{TEAMS[teams['4']]} - #1" and where(world, 4) == "Some other room"

        # Series over: everyone back where they came from and every match channel gone.
        for i in (2, 3):
            bot._click(str(i), ["vote", "1", "winner", "0"], {})
        await drain(bot)
        assert [where(world, i) for i in (1, 2, 3, 5)] == [None, "General", "General", "Lobby"]
        for _ in range(5):
            await real_sleep(0)
        assert list(world.channels.values()) == fixed
        assert e.match(1)["closed"] == 1 and not e.open_matches()
        world.members[1].add_roles.assert_awaited()
        assert len(world.home.messages) == 2  # result, then the panel reposted beneath it
        result = next(iter(world.home.messages.values()))
        assert result["embed"].title == "🏆 Blue Team won · Q #1"
        assert "view" in list(world.home.messages.values())[-1]
        names = lambda: [f.name for f in result["embed"].fields]
        assert names() == ["🔵 Blue Team · Won", "🟠 Orange Team", "🎞️ Want a report card?"]
        assert "Add replays" in [getattr(b, "label", "") for b in result["view"].children]
        reply = bot._click("1", ["mvp", "1"], {})
        assert "1" not in [o.value for o in reply["view"].children[0].options]
        bot._click("1", ["mvppick", "1"], {"values": ["2"]})
        await drain(bot)
        assert "⭐ MVP" in names()
        e.set_result(1, 1, "1")
        await drain(bot)
        assert names()[:2] == ["🔵 Blue Team", "🟠 Orange Team · Won"]  # corrected in place

        # Rematch: a majority starts a new match with the same teams.
        for i in ("1", "2", "3"):
            bot._click(i, ["rematch", "1"], {})
        await drain(bot)
        assert next(b for b in result["view"].children if b.label.startswith("Rematch")).disabled
        same = lambda mid: {p["user_id"]: p["team"] for p in e.players(mid)}
        assert same(1) == same(2) and any(c.name == "match-2" for c in world.channels.values())
        e.set_result(2, None, "1")
        await drain(bot)
        other = world.add(discord.TextChannel, "other")
        e.update_queue(q, "1", channel_id=other.id)
        await drain(bot)
        assert len(world.home.messages) == 1 and len(other.messages) == 1  # panel moved
    asyncio.run(go())


def test_already_in_voice_starts_at_once(world):
    async def go():
        e, bot = make_bot(world, 4)
        lobby, other = world.add(discord.VoiceChannel, "Lobby"), world.add(discord.VoiceChannel, "Yap")
        q = e.create_queue("Q", {"team_size": 2, "team_mode": "random", "ready_seconds": 0, "lobby_channel_id": lobby.id}, "1", world.home.id)
        for u in (1, 2, 3, 4):
            connect(world, u, other)
        for u in (1, 2, 3, 4):
            e.join(q, u)
        await drain(bot)
        assert e.match(1)["phase"] == "live" and all(where(world, u).endswith(" Team - #1") for u in (1, 2, 3, 4))
    asyncio.run(go())


def test_fallback_when_the_old_room_is_gone_or_refuses(world):
    async def go():
        e, bot = make_bot(world, 4)
        lobby, general, a, b = (world.add(discord.VoiceChannel, n) for n in ("Lobby", "General", "A", "B"))
        q = e.create_queue("Q", {"team_size": 2, "team_mode": "random", "best_of": 1, "ready_seconds": 0, "lobby_channel_id": lobby.id,
                                 "return_channel_id": general.id}, "1", world.home.id)
        connect(world, 1, a)
        connect(world, 2, b)
        connect(world, 3, lobby)
        connect(world, 4, lobby)
        for u in (1, 2, 3, 4):
            e.join(q, u)
        await drain(bot)
        assert all(where(world, u).endswith(" Team - #1") for u in (1, 2, 3, 4))
        # The bot restarts mid-match, one room is deleted and the other no longer lets the bot in.
        _, bot = make_bot(world, 4, e)
        await a.delete()
        move = world.members[2].move_to.side_effect

        async def refuses(channel):
            if channel is b:
                raise discord.Forbidden(response(403), "no access")
            await move(channel)
        world.members[2].move_to.side_effect = refuses
        e.set_result(1, 0, "1")
        bot._changed("match", 1)
        await drain(bot)
        assert where(world, 1) == where(world, 2) == "General" and where(world, 3) == where(world, 4) == "Lobby"
    asyncio.run(go())


def test_latecomer_is_moved_and_missing_lobby_does_not_block(world):
    async def go():
        e, bot = make_bot(world, 8)
        lobby = world.add(discord.VoiceChannel, "Lobby")
        q = e.create_queue("Q", {"team_size": 2, "team_mode": "random", "ready_seconds": 0, "lobby_channel_id": lobby.id}, "1", world.home.id)
        for u in (1, 2, 3, 4):
            e.join(q, u)
        await drain(bot)
        await speak(bot, world, 1, lobby)
        e.start_now(1)
        await drain(bot)
        assert where(world, 1).endswith(" - #1")
        await speak(bot, world, 2, lobby)
        assert where(world, 2).endswith(" - #1")
        await lobby.delete()
        for u in (5, 6, 7, 8):
            e.join(q, u)
        await drain(bot)
        assert e.match(2)["phase"] == "live"
    asyncio.run(go())


def test_dodgers_get_a_dm(world, monkeypatch):
    async def go():
        real_sleep = asyncio.sleep
        monkeypatch.setattr("inhouse.bot.asyncio.sleep", lambda _: real_sleep(0))
        e, bot = make_bot(world, 2)
        q = e.create_queue("6Mans", {"team_size": 1}, "1", world.home.id)
        for n in range(3):
            e.join(q, 1)
            e.join(q, 2)
            mid = e.active_match_of(1)["id"]
            if n == 1:  # closed DMs must not break anything
                world.members[1].send.side_effect = discord.Forbidden(response(403), "closed")
            bot._click("1", ["decline", str(mid)], {})
            await drain(bot)
            world.members[1].send.side_effect = None
            e.set_result(mid, None, "1")
            await drain(bot)
        first, _, last = [c.args[0].split("\n\n**Didn't mean to?**")[0] for c in world.members[1].send.await_args_list]
        assert first == ("⚠️ **Warning:** You didn't ready up for match #1 in **6Mans**. That's 1 of 3. "
                         "Reach 3 within a week and you'll be banned from queueing for 1 hour.")
        assert last == ("You didn't ready up for match #3 in **6Mans**. That's 3 in a week, so you can't queue for 1 hour. "
                        f"You can again <t:{int(e.user(1)['banned_until'])}:R>.")
        world.members[2].send.assert_not_awaited()
    asyncio.run(go())


def test_queue_message_says_who_joined_or_left(world):
    async def go():
        e, bot = make_bot(world, 2)
        q = e.create_queue("6Mans", {"team_size": 1}, "1", world.home.id)
        await drain(bot)
        shown = lambda: next(iter(world.home.messages.values()))["embed"].description.split("\n\n⏳")[0]
        e.join(q, 1)
        assert f"still want to queue <t:{int(e.queue_view(e.queue(q))['resets_at'])}:R>" in bot.joined(["1"], q)
        await drain(bot)
        assert shown() == "**Player Joined Queue!**\n**P1**\n\n**Queue 1/2** ▰▱\n**P1**"
        e.leave(q, 1)
        await drain(bot)
        assert shown().startswith("**Player Left Queue!**\n**P1**\n\n**Queue 0/2**")
        e.join(q, 1)
        await drain(bot)
        e.join(q, 2)
        await drain(bot)
        assert shown().startswith("**Queue 0/2**")  # the match took them; nobody "left"
    asyncio.run(go())


def test_win_streaks_are_called_out(world):
    async def go():
        e, bot = make_bot(world, 4)
        results = world.add(discord.TextChannel, "results")
        q = e.create_queue("Q", {"team_size": 2, "best_of": 1, "ready_seconds": 0, "team_mode": "random",
                                 "mmr_mode": "on", "allow_tie": True, "results_channel_id": results.id}, "1", world.home.id)

        async def play(winner):
            """Player 1's team wins, or loses."""
            results.log.clear()
            for i in range(1, 5):
                e.join(q, i)
            mid = e.active_match_of(1)["id"]
            e._run("UPDATE match_players SET team=(user_id>'2') WHERE match_id=?", mid)  # 1 and 2 against 3 and 4
            e.set_result(mid, winner, "1")
            await drain(bot)
            return mid, [x for x in results.log if x]
        assert [(await play(0))[1] for _ in range(2)] == [[], []]
        assert (await play(0))[1] == ["🔥 **Win streak!** **P1** has won **3 in a row**!\n🔥 **Win streak!** **P2** has won **3 in a row**!"]
        assert (await play(TIE))[1] == []
        for _ in range(3):
            await play(0)
        mid, said = await play(1)
        assert said == ["🧊 **Win streak over!** **P3** and **P4** ended **P1**'s **3-win streak**.\n"
                        "🧊 **Win streak over!** **P3** and **P4** ended **P2**'s **3-win streak**."]
        results.log.clear()
        e.set_result(mid, 0, "1")  # correcting a result doesn't announce anything again
        await drain(bot)
        assert not [x for x in results.log if x]
        e.update_queue(q, "1", config={"streaks": False})
        assert (await play(0))[1] == []
    asyncio.run(go())


def test_separate_results_channel(world):
    async def go():
        e, bot = make_bot(world, 2)
        results = world.add(discord.TextChannel, "results")
        q = e.create_queue("Q", {"team_size": 1, "best_of": 1, "ready_seconds": 0, "results_channel_id": results.id},
                           "1", world.home.id)
        await drain(bot)
        panel = list(world.home.messages)
        e.join(q, 1)
        e.join(q, 2)
        await drain(bot)
        for i in ("1", "2"):
            bot._click(i, ["vote", "1", "winner", "0"], {})
        await drain(bot)
        assert len(results.messages) == 1 and list(world.home.messages) == panel
    asyncio.run(go())


def test_restart_while_waiting_in_lobby(world):
    async def go():
        e, bot = make_bot(world, 4)
        lobby = world.add(discord.VoiceChannel, "Lobby")
        q = e.create_queue("Q", {"team_size": 2, "team_mode": "random", "ready_seconds": 0, "lobby_channel_id": lobby.id}, "1", world.home.id)
        for u in (1, 2, 3, 4):
            e.join(q, u)
        await drain(bot)
        for u in (1, 2, 3, 4):  # all arrive while the bot is down
            connect(world, u, lobby)
        e.listeners.clear()
        _, again = make_bot(world, 4, e)
        for mid in e.open_matches():
            again._changed("match", mid)
        await drain(again)
        assert e.match(1)["phase"] == "live" and where(world, 1).endswith(" - #1")
        assert sum(c.name == "match-1" for c in world.channels.values()) == 1
    asyncio.run(go())


def test_links_only_when_discord_accepts_them(world):
    for url, expected in (("http://localhost:8000", None), ("http://127.0.0.1:8000", None),
                          ("https://q.example.com", "https://q.example.com/match/1")):
        bot = connected(Engine(), url)
        assert bot.link("/match/1") == expected


def test_commands_are_valid(world):
    _, bot = make_bot(world, 0)
    commands = {c.name: c.to_dict(bot.tree) for c in bot.tree.get_commands()}
    needed = {o["name"] for o in commands["setup"]["options"] if o.get("required")}
    assert needed == {"name", "team_size", "lobby"}
    assert "settings" in commands


def test_cancelled_match_cleans_up(world, monkeypatch):
    async def go():
        real_sleep = asyncio.sleep
        monkeypatch.setattr("inhouse.bot.asyncio.sleep", lambda _: real_sleep(0))
        e = Engine()
        bot = connected(e)
        for i in (1, 2):  # neither is in the server any more
            e.upsert_user(i, f"P{i}")
        q = e.create_queue("Q", {"team_size": 1}, "1", world.home.id)
        e.join(q, 1)
        e.join(q, 2)
        await drain(bot)
        e.decline(1, 2)
        await drain(bot)
        e.set_result(1, None, "1")
        await drain(bot)
        for _ in range(5):
            await real_sleep(0)
        assert list(world.channels.values()) == [world.home] and not e.open_matches()
        assert len(world.home.messages) == 1  # no result posted for a cancelled match
    asyncio.run(go())


@pytest.mark.parametrize("best_of", [1, 5, 7])
def test_other_series_lengths(world, best_of):
    async def go():
        e, bot = make_bot(world, 2)
        q = e.create_queue("Q", {"team_size": 1, "best_of": best_of, "ready_seconds": 0}, "1", world.home.id)
        e.join(q, 1)
        e.join(q, 2)
        await drain(bot)
        text = next(c for c in world.channels.values() if c.name == "match-1")
        panel = next(iter(text.messages.values()))
        votes = [b.custom_id.split(":")[-1] for b in panel["view"].children if ":winner:" in (b.custom_id or "")]
        assert votes == ["0", "1"] and (f"Best of {best_of}" in panel["embed"].description) == (best_of > 1)
        for i in ("1", "2"):
            bot._click(i, ["vote", "1", "winner", "1"], {})
        m = e.match_view(e.match(1))
        assert m["phase"] == "done" and m["winner"] == 1
    asyncio.run(go())


@pytest.mark.parametrize("size, mode", [(1, "captains"), (2, "captains"), (3, "captains"), (3, "vote")])
def test_playing_alone_with_test_players(world, monkeypatch, size, mode):
    async def go():
        real_sleep = asyncio.sleep
        monkeypatch.setattr("inhouse.bot.asyncio.sleep", lambda _: real_sleep(0))
        me = 123456789012345678
        e, bot = make_bot(world, 1)
        member = world.members[me] = world.members.pop(1)
        member.id = me
        member.move_to = AsyncMock(side_effect=lambda channel: connect(world, me, channel))
        e.upsert_user(me, "Me")
        lobby, general = world.add(discord.VoiceChannel, "Lobby"), world.add(discord.VoiceChannel, "General")
        q = e.create_queue("Q", {"team_size": size, "team_mode": mode, "mmr_mode": "vote", "lobby_channel_id": lobby.id,
                                 "return_channel_id": general.id}, str(me), world.home.id)
        fill = next(c for c in bot.tree.get_commands() if c.name == "testfill").callback
        clear = next(c for c in bot.tree.get_commands() if c.name == "testclear").callback
        user = SimpleNamespace(id=me, display_name="Me",
                               display_avatar=SimpleNamespace(with_size=lambda _: SimpleNamespace(url="")))
        ask = SimpleNamespace(user=user, channel_id=world.home.id, response=SimpleNamespace(send_message=AsyncMock()))
        await fill(ask)  # joins me too
        mid = e.active_match_of(me)["id"]
        connect(world, me, lobby)
        bot._click(str(me), ["ready", str(mid)], {})

        async def until(phase):
            for _ in range(400):
                m = e.match_view(e.match(mid))
                if m["phase"] == phase:
                    return
                for kind, choice in (("team", "captains"),):
                    if kind in m["deciding"] and str(me) not in m["votes"][kind].get(choice, []):
                        bot._click(str(me), ["vote", str(mid), kind, choice], {})
                if m["turn"] == str(me):
                    free = [p["id"] for p in m["players"] if p["team"] is None]
                    bot._click(str(me), ["pick", str(mid)], {"values": free[:1]})
                bot.dummies.step()
                await drain(bot)
            raise AssertionError(f"stuck in {e.match(mid)['phase']}")
        await until("live")
        await drain(bot)
        assert where(world, me) == "Lobby" if size == 1 else where(world, me).endswith(f" - #{mid}")
        text = next(c for c in world.channels.values() if c.name == f"match-{mid}")
        assert all("<@10" not in (line or "") for line in text.log)  # no broken mentions
        for _ in range(20):  # nobody votes before I do
            bot.dummies.step()
        assert e.tally(mid, "winner") == {}
        bot._click(str(me), ["vote", str(mid), "winner", "0"], {})
        await until("done")
        await drain(bot)
        assert where(world, me) == "Lobby" and e.mmr(q, me) != (600 if size == 1 else 1000)
        await clear(ask)
        await drain(bot)
        assert e.mmr(q, me) == (600 if size == 1 else 1000) and e.history() == [] and e.leaderboard(q) == []
        await fill(ask)  # and it can be done again
        await clear(ask)
        assert not e.active_match_of(me) and not e.entries(q)
    asyncio.run(go())


def test_clearing_tests_keeps_real_matches(world):
    e, bot = make_bot(world, 2)
    q = e.create_queue("Q", {"team_size": 1, "best_of": 1, "ready_seconds": 0}, "1")

    def play(a, b=None):
        e.join(q, a)
        if b:
            e.join(q, b)
        else:
            bot.dummies.fill_test(q)
        e.set_result(e.active_match_of(a)["id"], 0, "1")
    play(1, 2)
    expected = {u: e.rating(q, u) for u in (1, 2)}
    play(1)
    assert e.remove_players(__import__("inhouse.dummies", fromlist=["x"]).TEST_IDS, "1") == 1
    assert {u: e.rating(q, u) for u in (1, 2)} == expected and len(e.history()) == 1


def test_role_buttons(world, monkeypatch):
    async def go():
        e, bot = make_bot(world, 1)
        monkeypatch.setattr("inhouse.bot.RANK_EMOJI", {x: f"<:rank_{x}:1>" for x, *_ in medals.RANKS.values()})
        home, me = world.home, world.members[1]
        await medals.refresh(bot)  # nothing asked for yet
        assert not home.messages
        access, pings = await world.create_role(name="Access"), await world.create_role(name="Pings")
        mine = await world.create_role(name="0-1300")
        for r in world.roles.values():
            r.managed, r.permissions = False, discord.Permissions.none()
        room = world.add(discord.TextChannel, "members")
        room.overwrites_for.side_effect = lambda r: discord.PermissionOverwrite(view_channel=True if r is access else None)
        for r, name in ((access, "Access"), (pings, "1s")):
            e.create_queue(name, {"team_size": 1, "ping_role_id": str(r.id)}, "1", home.id)
        e.set_meta("medals", {"roles": {}, "channel": home.id, "message": 0})  # owed: posted at startup
        await medals.refresh(bot)
        await medals.refresh(bot)
        await medals.post(bot, home)
        (message,) = home.messages.values()  # updated in place, never copied
        roles = e.get_meta("medals")["roles"]
        assert roles["0-1300"] == mine.id and len(world.roles) == 6  # an existing role is used, three are made
        labels = {b.label: b.custom_id for b in message["view"].children}
        assert list(labels) == [*medals.RANKS, "1s"]  # dropping Access would hide a channel, so it has no button
        for r in world.roles.values():
            r.permissions = discord.Permissions.none()

        async def press(label):
            i = MagicMock(user=me, type=discord.InteractionType.component, data={"custom_id": labels[label]})
            kind, key = labels[label].split(":")[1:]
            return await (medals.choose(bot, me, key) if kind == "rank" else bot.toggle_role(me, key))
        assert "pings for **1s**" in await press("1s") and "now in **0-1300**" in await press("0-1300")
        me.add_roles.assert_awaited_with(mine, reason="Chose their MMR range")
        me.roles = [mine, pings]
        top = world.roles[roles["1700 and up"]]
        assert "now in **1700 and up**" in await press("1700 and up")
        assert me.add_roles.await_args.args[0] is top and me.remove_roles.await_args.args == (mine,)  # swapped, pings kept
        assert "Removed" in await press("0-1300") and "Removed" in await press("1s")
        assert "isn't on offer" in await medals.choose(bot, me, str(access.id))
        top.permissions = pings.permissions = discord.Permissions(mention_everyone=True)
        assert "staff permissions" in await press("1700 and up") and "staff permissions" in await press("1s")
        world.default_role.permissions = discord.Permissions(mention_everyone=True)  # everyone can already, so it adds nothing
        assert "now in" in await press("1700 and up") and "Removed" in await press("1s")
        top.permissions = discord.Permissions(administrator=True)
        assert "staff permissions" in await press("1700 and up")
        home.messages.clear()  # deleted by an admin: it isn't posted again
        await medals.refresh(bot)
        await medals.refresh(bot)
        assert not home.messages
    asyncio.run(go())


def test_match_option_votes_in_discord(world):
    async def go():
        e, bot = make_bot(world, 4)
        q = e.create_queue("Q", {"team_size": 2, "best_of": 1, "ready_seconds": 0, "team_mode": "vote",
                                 "mmr_mode": "vote"}, "1", world.home.id)
        for i in range(1, 5):
            e.join(q, i)
        await drain(bot)
        text = next(c for c in world.channels.values() if c.name == "match-1")
        rows = lambda: [[b["label"] for b in r["components"] if "custom_id" in b]
                        for r in next(iter(text.messages.values()))["view"].to_components()]
        assert rows()[:3] == [["Captains (0/3)", "Random teams (0/3)"], ["Disable MMR (0/3)"], ["Cancel match"]]
        looks = lambda: [(b.get("emoji", {}).get("name"), b["style"]) for r in next(m["view"] for m in reversed(text.messages.values()) if m.get("view")).to_components()
                         for b in r["components"] if "custom_id" in b]
        assert looks() == [("👑", 1), ("🎲", 3), ("🚫", 2), ("✖️", 4)]  # each choice has its own emoji and color
        for i in "123":
            bot._click(i, ["vote", "1", "mmr", "off"], {})
        await drain(bot)
        assert rows()[1] == ["Disable MMR (3/3)"] and len(text.log) == 1  # still deciding teams, no new ping
        for i in "123":
            bot._click(i, ["vote", "1", "team", "random"], {})
        await drain(bot)
        assert e.match(1)["phase"] == "live"
        assert "MMR is off" in list(text.messages.values())[-1]["embed"].description
        assert looks()[:2] == [("🔵", 1), ("🟠", 2)] and looks()[-1] == ("✖️", 4)
        for i in "123":
            bot._click(i, ["vote", "1", "winner", "0"], {})
        await drain(bot)
        result = next(m["embed"] for m in world.home.messages.values() if " won · " in m["embed"].title)
        assert result.footer.text == "MMR was off for this match"
        assert "+" not in result.fields[0].value and " 1000" in result.fields[0].value
        assert e.leaderboard(q) == []
    asyncio.run(go())


@pytest.mark.parametrize("role, pinged", [(None, "<@1> Nobody"), (True, "<@&55> Nobody"), (False, "<@&55> <@1> Nobody")])
def test_admins_are_pinged_when_nobody_votes(world, role, pinged):
    async def go():
        e, bot = make_bot(world, 4)
        now = [1000.0]
        e.clock = lambda: now[0]
        if role is not None:
            world.roles[55] = MagicMock(spec=discord.Role, id=55, mention="<@&55>", mentionable=role)
            e.set_meta("admin_role", 55)
        q = e.create_queue("Q", {"team_size": 1, "ready_seconds": 0}, "1", world.home.id)
        e.join(q, 1)
        e.join(q, 2)
        await drain(bot)
        text = next(c for c in world.channels.values() if c.name == "match-1")
        if role is not None:
            assert world.roles[55] in world.made_text.call_args.kwargs["overwrites"]
        now[0] += 3601
        e.tick()
        await drain(bot)
        assert text.log[-1] == f"{pinged} voted for match #1. Who won?"
        ask = list(text.messages.values())[-1]
        assert ask["allowed_mentions"].roles is True
        assert [b.label for b in ask["view"].children] == ["Blue Team won", "Orange Team won", "Cancel match"]
        count = len(text.log)
        _, bot = make_bot(world, 4, e)  # a restart doesn't ping again
        bot._changed("match", 1)
        await drain(bot)
        assert len(text.log) == count

        user = lambda uid, staff=False, roles=(): SimpleNamespace(
            id=uid, guild_permissions=SimpleNamespace(manage_channels=staff), roles=[SimpleNamespace(id=r) for r in roles])
        assert bot._settle(user(2), "1", "0") == "Only admins can settle this."
        assert e.match(1)["phase"] == "live"
        admin = user(3, roles=[55]) if role is not None else user(3, staff=True)
        assert bot._settle(admin, "1", "1") == "Match #1 settled." and e.match(1)["winner"] == 1
    asyncio.run(go())


def test_leaderboard_shows_the_past_day(world):
    e, bot = make_bot(world, 2)
    q = e.create_queue("Q", {"team_size": 1, "best_of": 1, "ready_seconds": 0}, "1", world.home.id)
    e.join(q, 1)
    e.join(q, 2)
    e.set_result(1, 0, "1")
    up, down = bot.board(e.queue(q))["embed"].description.split("\n")
    assert "📈 +" in up and "📉 -" in down
    now = e.clock()
    e.clock = lambda: now + 90000
    assert "📈" not in bot.board(e.queue(q))["embed"].description


def test_leaderboard_pages_show_everyone(world):
    async def go():
        e, bot = make_bot(world, 2)
        q = e.create_queue("Q", {"team_size": 1}, "1", world.home.id)
        assert "No matches" in bot.board(e.queue(q))["embed"].description and "view" not in bot.board(e.queue(q))
        for i in range(1, 232):  # more than the 200 it used to stop at
            e.upsert_user(5000 + i, f"Player {i}")
            e._run("INSERT INTO ratings(queue_id,season,user_id,mmr,sigma,wins,peak) VALUES(1,1,?,?,5,1,2000)",
                   str(5000 + i), 2000 - i)
        i = interaction(world, 1)
        await command(bot, "leaderboard").callback(i, q)
        sent, seen = i.response.send_message.call_args.kwargs, []
        assert not sent["ephemeral"]
        while True:
            seen += [5000 + int(x) for x in re.findall(r"\*\*Player (\d+)\*\*", sent["embed"].description)]
            assert len(sent["embed"].description) <= 4096 and "231 players" in sent["embed"].footer.text
            back, at, on = sent["view"].children
            assert back.disabled == (len(seen) <= 15) and at.disabled
            if on.disabled:
                break
            i.type, i.data, i.response.edit_message = discord.InteractionType.component, {"custom_id": on.custom_id}, AsyncMock()
            await bot.pressed(i)
            sent = i.response.edit_message.call_args.kwargs
        assert seen == [5000 + n for n in range(1, 232)] and at.label == "Page 16 of 16"
        assert len(bot.board(e.queue(q), 99)["embed"].description.splitlines()) == 6  # a page that's gone shows the last one
    asyncio.run(go())


def command(bot, name):
    return next(c for c in bot.tree.get_commands() if c.name == name)


def interaction(world, uid):
    i = MagicMock()
    i.user, i.channel_id = world.members[uid], world.home.id
    for n, m in world.members.items():
        m.bot, m.display_name = False, f"P{n}"
        m.display_avatar.with_size.return_value.url = ""
    i.response.send_message, i.response.defer, i.followup.send = AsyncMock(), AsyncMock(), AsyncMock()
    i.response.is_done = lambda: i.response.defer.called
    return i


def test_party_buttons_and_nearly_full_ping(world):
    async def go():
        e, bot = make_bot(world, 6)
        q = e.create_queue("Q", {"team_size": 2, "ping_role_id": "77", "ping_left": 1}, "1", world.home.id)
        await drain(bot)
        i = interaction(world, 1)
        world.members[2].bot = False
        await command(bot, "party").get_command("invite").callback(i, world.members[2])
        assert i.response.send_message.call_args.kwargs["view"].children[0].custom_id == "iq:accept:1"
        assert "P1" in bot._click("2", ["accept", "1"], {})
        assert "with P1" in bot._click("2", ["join", str(q)], {})
        await drain(bot)
        pings = lambda: [m for m in world.home.messages.values() if "needs" in (m["content"] or "")]
        assert not pings()  # two short
        bot._click("3", ["join", str(q)], {})
        await drain(bot)
        (ping,) = pings()
        assert "<@&77>" in ping["content"] and "needs **1 more**" in ping["content"]
        assert [r.id for r in ping["allowed_mentions"].roles] == [77]
        bot._click("3", ["leave", str(q)], {})
        await drain(bot)
        bot._click("3", ["join", str(q)], {})
        await drain(bot)
        assert len(pings()) == 1  # not again so soon
    asyncio.run(go())


def test_locked_panel_and_start_from_voice(world):
    async def go():
        e, bot = make_bot(world, 2)
        q = e.create_queue("Q", {"team_size": 1}, "1", world.home.id)
        i = interaction(world, 1)
        await command(bot, "lock").callback(i, None)
        await drain(bot)
        panel = next(iter(world.home.messages.values()))
        assert "Locked" in panel["embed"].description and panel["view"].children[0].disabled
        room = world.add(discord.VoiceChannel, "Yap")
        for uid in (1, 2):
            world.members[uid].bot = False
            connect(world, uid, room)
        await command(bot, "startfromvc").callback(i, None)
        assert e.active_match_of(2)["phase"] == "ready"
        await command(bot, "compare").callback(i, world.members[2], None)
        assert "Between them" in str(i.response.send_message.call_args.kwargs["embed"].to_dict())
    asyncio.run(go())


def test_transcript_covers_the_whole_match(world, monkeypatch):
    async def go():
        real_sleep = asyncio.sleep
        monkeypatch.setattr("inhouse.bot.asyncio.sleep", lambda _: real_sleep(0))
        e, bot = make_bot(world, 6)
        q = e.create_queue("Q", {"team_size": 3, "team_mode": "vote", "mmr_mode": "vote"}, "1", world.home.id)
        for i in range(1, 7):
            e.join(q, i)
        await drain(bot)
        text = next(c for c in world.channels.values() if c.name == "match-1")
        for i in range(1, 7):
            e.ready(1, i)
        await drain(bot)
        for i in range(1, 5):
            e.vote(1, i, "team", "captains")
        await drain(bot)
        while (m := e.match(1))["phase"] == "draft":
            e.pick(1, e.draft_turn(m), next(p["user_id"] for p in e.players(1) if p["team"] is None))
            await drain(bot)
        person = SimpleNamespace(id=1, display_name="P1", bot=False,
                                 display_avatar=SimpleNamespace(with_size=lambda _: SimpleNamespace(url="")))
        png = SimpleNamespace(id=5, filename="score.png", content_type="image/png", size=20,
                              read=AsyncMock(return_value=b"\x89PNG\r\n\x1a\nxx"))
        fake = SimpleNamespace(id=6, filename="page.png", content_type="image/png", size=20,
                               read=AsyncMock(return_value=b"<html>"))
        text.messages[9001] = {"content": "gg <@2>", "raw": {"author": person, "attachments": [png, fake]}}
        text.messages[9002] = {"content": "", "raw": {"author": person}}
        for i in range(1, 5):
            e.vote(1, i, "winner", "0")
        await drain(bot)
        for _ in range(20):
            await real_sleep(0)
        await drain(bot)
        assert text.id not in world.channels
        log = e.transcript(1)
        seen = "\n".join(x["text"] + "".join(b["title"] + b["text"] + str(b["fields"]) for b in x["embeds"]) for x in log)
        for part in ("Everyone readied up", "MMR **on**", "Captains: **4**", " picked **", "Votes", "gg @P2"):
            assert part in seen, part
        said = next(x for x in log if "gg" in x["text"])
        assert [f["image"] for f in said["files"]] == [True, False]
        assert e.transcript_image(1, "5")["type"] == "image/png" and not e.transcript_image(1, "6")
        assert [x["hidden"] for x in log if x["name"] == "P1"] == [False, True]
        result = next(x for x in world.home.messages.values() if " won · " in (x["embed"].title or ""))
        assert "iq:transcript:1" in [getattr(b, "custom_id", None) for b in result["view"].children]
        reply = bot._click("3", ["transcript", "1"], {})
        assert "gg @P2" in reply["file"].fp.read().decode("utf-8-sig")
    asyncio.run(go())


def test_new_commands(world):
    async def go():
        e, bot = make_bot(world, 2)
        q = e.create_queue("Sixes", {"team_size": 1}, "1", world.home.id)
        i = interaction(world, 1)
        said = lambda: i.response.send_message.call_args
        i.user.guild_permissions = SimpleNamespace(manage_channels=False)
        await command(bot, "help").callback(i)
        (one,) = said().kwargs["embeds"]
        assert "/party invite" in one.description and "/setup" not in one.description
        i.user.guild_permissions.manage_channels = True
        await command(bot, "help").callback(i)
        assert "/map add" in "".join(c.kwargs["embed"].description for c in i.followup.send.call_args_list)
        await command(bot, "ign").callback(i, "Booster")
        assert e.ign(1) == "Booster"
        maps = command(bot, "map")
        await maps.get_command("add").callback(i, q, "Mannfield, Neo Tokyo")
        await maps.get_command("selection").callback(i, q, "vote")
        await maps.get_command("remove").callback(i, q, "mannfield")
        assert e.queue_view(e.queue(q))["config"]["maps"] == ["Neo Tokyo"]
        await maps.get_command("remove").callback(i, q, "Neo Tokyo")  # the last one also turns maps off
        assert e.queue_view(e.queue(q))["config"]["map_mode"] == "none"
        await command(bot, "info").callback(i, None)
        assert "1v1" in words(said().kwargs["embed"])
        e.join(q, 1)
        e.join(q, 2)
        await command(bot, "forcestart").callback(i, 1)
        assert e.match(1)["phase"] == "live"
        await drain(bot)
        room = next(c for c in world.channels.values() if c.name == "match-1")
        panel = list(room.messages.values())[-1]["embed"]
        assert "Password" in str(panel.to_dict()) and "Booster" in str(panel.to_dict())
        await command(bot, "cancel").callback(i, 1)
        assert e.match(1)["phase"] == "cancelled"
        e.ban(2, 600, "late", "1")
        await command(bot, "banlist").callback(i)
        assert "late" in words(said().kwargs["embed"])
        await command(bot, "logs").callback(i)
        assert "banned" in said().kwargs["embed"].description
        with pytest.raises(Exception, match="type the queue's name"):
            await command(bot, "endqueue").callback(i, q, "nope")
        await command(bot, "newseason").callback(i, q, "sixes")
        assert e.queue(q)["season"] == 2
        await command(bot, "endqueue").callback(i, q, "sixes")
        assert not e.queues()
    asyncio.run(go())


def test_rank_emoji_upload_once(world, monkeypatch):
    async def go():
        from inhouse import bot as module
        monkeypatch.setattr(module, "RANK_EMOJI", {})
        e, bot = make_bot(world, 2)

        class Emoji:
            name = "rank_b"
            __str__ = lambda self: "<:rank_b:5>"
        bot.client.fetch_application_emojis = AsyncMock(return_value=[Emoji()])
        bot.client.create_application_emoji = AsyncMock(side_effect=lambda name, image: f"<:{name}:9>")
        await bot.client._rank_emoji()
        assert bot.client.create_application_emoji.await_count == 9  # one was already there
        p = {"rank": {"name": "B", "icon": "b"}}
        assert module.rank_text(p) == "<:rank_b:5>" and module.rank_text(p, icon=False) == "B"
        i = interaction(world, 1)
        i.user.guild_permissions = SimpleNamespace(manage_channels=True)
        await command(bot, "serverstats").callback(i)
        assert "**0** matches" in i.response.send_message.call_args.kwargs["embed"].description
        await command(bot, "setign").callback(i, world.members[2], "Ace")
        assert e.ign(2) == "Ace"
    asyncio.run(go())


def test_queue_panel_stays_at_the_bottom(world, monkeypatch):
    async def go():
        monkeypatch.setattr("inhouse.bot.SINK_AFTER", 0)
        e, bot = make_bot(world, 2)
        home = world.home
        queues = [e.create_queue(n, {"team_size": 1}, "1", home.id) for n in ("A", "B")]  # two sharing a channel
        await drain(bot)

        async def posted(channel, **kw):
            channel.last_message_id = max(channel.messages, default=0)
            await bot.message(SimpleNamespace(channel=channel, author=SimpleNamespace(bot=False), guild=world))
            await asyncio.gather(*bot.jobs)
            await drain(bot)

        def bottom():
            return list(home.messages)[-2:] == [int(e.queue(q)["message_id"]) for q in queues]
        sends = home.send.await_count
        await posted(home)  # the panels' own messages change nothing, or they'd chase each other forever
        assert home.send.await_count == sends and bottom()
        await home.send("hello")
        assert not bottom()
        await posted(home)
        assert bottom() and len(home.messages) == 3
        sends = home.send.await_count
        for _ in range(5):  # a burst moves them once
            bot.sink(home.id)
        await home.send("again")
        await posted(home)
        assert home.send.await_count == sends + 3 and bottom()
        sends = home.send.await_count
        bot.sink(home.id, True)  # private replies count too
        await asyncio.gather(*bot.jobs)
        await drain(bot)
        assert home.send.await_count == sends + 2 and bottom()
        other = world.add(discord.TextChannel, "general")
        await posted(other)
        assert not bot.sinking and not other.messages
    asyncio.run(go())


def test_status_follows_the_queues(world, monkeypatch):
    async def go():
        monkeypatch.setattr("inhouse.bot.STATUS_EVERY", 0.05)
        e, bot = make_bot(world, 4)
        client = bot.client
        q = e.create_queue("6Mans", {"team_size": 2}, "1", world.home.id)
        client.ws, client.change_presence, client.wait_until_ready = object(), AsyncMock(), AsyncMock()
        said = lambda: client.change_presence.await_args.kwargs["activity"].name
        job = asyncio.create_task(client._status())
        await asyncio.sleep(0.02)
        assert said() == "Queues are open · /join"
        for i in (1, 2, 3):  # a rush of joins is one update, a moment later
            e.join(q, i)
        assert client.change_presence.await_count == 1
        await asyncio.sleep(0.1)
        assert said() == "6Mans 3/4" and client.change_presence.await_count == 2
        e.join(q, 4)
        await asyncio.sleep(0.12)
        assert said() == "1 match on"
        job.cancel()
    asyncio.run(go())


def test_pings_link_to_the_queue_channel(world):
    async def go():
        e, bot = make_bot(world, 4)
        chat = world.add(discord.TextChannel, "yap-spot")
        q = e.create_queue("6Mans", {"team_size": 1, "ping_role_id": "77", "ping_channel_id": str(chat.id)}, str(world.home.id), world.home.id)
        e.join(q, 1)
        await bot.ask_players(q, 1)
        assert f"Queue up in <#{world.home.id}>" in chat.log[-1]
        cfg = json.loads(e.queue(q)["config"])
        await bot._ask_for_sub({"id": 5, "queue_id": q, "queue": "6Mans", "open": 1, "deadline": 9e9}, {}, world.home)
        assert "needs 1 more player" in chat.log[-1] and f"<#{world.home.id}>" in chat.log[-1]
        assert not bot._where({**cfg, "ping_channel_id": str(world.home.id)}, world.home.id)  # already there
        assert not bot._where({**cfg, "ping_channel_id": ""}, world.home.id)
    asyncio.run(go())


def test_pings_are_deleted_after_half_an_hour(world):
    async def go():
        e, bot = make_bot(world, 4)
        now = [e.clock()]
        e.clock = lambda: now[0]
        q = e.create_queue("6Mans", {"team_size": 2, "ping_role_id": "77"}, str(world.home.id), world.home.id)
        e.join(q, 1)
        await bot.ask_players(q, 1)
        cfg = e.queue_view(e.queue(q))["config"]
        now[0] += 600
        _, later = await bot._send_ping(cfg, world.home, content="match needs a sub")
        other = await world.home.send("not a ping")
        first = bot.pings[0][1]

        async def tick(by):
            now[0] += by
            Server.tick(bot)
            await asyncio.sleep(0.02)
        await tick(1190)
        assert first in world.home.messages
        bot.pings = e.get_meta("pings")  # what a restart reads back
        assert len(bot.pings) == 2
        await tick(11)
        assert first not in world.home.messages and later.id in world.home.messages
        real, world.home.get_partial_message.side_effect = world.home.get_partial_message.side_effect, ConnectionError("dropped")
        await tick(600)
        assert later.id in world.home.messages and len(bot.pings) == 1  # tried again a minute later
        world.home.get_partial_message.side_effect = real
        await tick(61)
        assert later.id not in world.home.messages and other.id in world.home.messages
        assert bot.pings == e.get_meta("pings") == []
    asyncio.run(go())


def test_status_waits_out_a_dropped_connection(world, monkeypatch, caplog):
    import aiohttp

    async def go():
        monkeypatch.setattr("inhouse.bot.STATUS_EVERY", 0.01)
        _, bot = make_bot(world, 4)
        client = bot.client
        client.ws, client.wait_until_ready = object(), AsyncMock()
        client.change_presence = AsyncMock(side_effect=aiohttp.ClientConnectionResetError("Cannot write to closing transport"))
        client.news.set()
        job = asyncio.create_task(client._status())
        await client.on_disconnect()
        await asyncio.sleep(0.05)
        assert client.change_presence.await_count == 1 and not client.shown_status
        assert not [r for r in caplog.records if r.levelname == "ERROR"]
        client.change_presence = AsyncMock()
        await client.on_resumed()  # back, so it goes out now instead of at the next turn
        await asyncio.sleep(0.05)
        assert client.change_presence.await_count == 1 and client.shown_status == "Queues are open · /join"
        client.change_presence, client.shown_status = AsyncMock(side_effect=ValueError("a real problem")), ""
        client.news.set()
        await asyncio.sleep(0.05)
        assert "couldn't update the status" in caplog.text  # anything else is still an error
        job.cancel()
    asyncio.run(go())


def test_status_takes_turns_with_the_website(world):
    async def go():
        e, bot = make_bot(world, 4)
        client = bot.client
        q = e.create_queue("6Mans", {"team_size": 1}, "1", world.home.id)
        bot.settings.public_url = "https://6mans.com"
        client.ws, client.change_presence = object(), AsyncMock()

        async def turn(by=1):
            client.status_turn += by
            await client.show_status()
            return client.change_presence.await_args.kwargs["activity"].name
        assert [await turn(0), await turn(), await turn(), await turn(), await turn()] == [
            "Queues are open · /join", "🌐 6mans.com", "Queues are open · /join", "🌐 6mans.com", "Queues are open · /join"]
        await turn()
        e.join(q, 1)  # news doesn't wait for its turn
        assert await turn(0) == "6Mans 1/2" and await turn(2) == "🌐 6mans.com"
        e.join(q, 2)
        m = e.open_matches()[0]
        e.ready(m, 1), e.ready(m, 2)
        e.set_result(m, 0, "1")
        await turn(0)
        lines = client.status_lines()
        assert lines[1::2] == ["🌐 6mans.com"] * (len(lines) // 2)
        assert any(x.startswith("👑 ") and "leads 6Mans" in x for x in lines) and "🏁 1 match played · 1 in past 24h" in lines
        # The new total shows as soon as a match ends, and people coming and going all night don't hide any line.
        for u in (3, 4):
            e.join(q, u)
        m = e.open_matches()[-1]
        e.ready(m, 3), e.ready(m, 4)
        both = "🏁 2 matches played · 2 in past 24h"
        assert await turn() != both
        e.set_result(m, 0, "3")
        assert await turn(0) == both
        seen = set()
        for i in range(2 * len(lines)):
            seen.add(await turn())
            (e.leave if i % 2 else e.join)(q, 1)
            await turn(0)
        assert {both, "🌐 6mans.com"} <= seen and any(x.startswith("👑 ") for x in seen)
        # The day's count drops by itself as matches get old, without breaking in on another line.
        e._run("UPDATE matches SET finished_at=finished_at-90000 WHERE id=(SELECT MIN(id) FROM matches)")
        assert "🏁 2 matches played · 1 in past 24h" in client.status_lines()
        await turn()
        before = client.status_news
        await turn(0)
        assert client.status_news == before == ""
        e._run("UPDATE matches SET finished_at=finished_at-90000")
        assert "🏁 2 matches played" in client.status_lines()
    asyncio.run(go())


def test_several_staff_roles(world, monkeypatch, tmp_path):
    from inhouse import config
    monkeypatch.setattr(config, "load_dotenv", lambda: None)
    for k, v in {"DATA_DIR": str(tmp_path), "DISCORD_TOKEN": "t", "DISCORD_CLIENT_ID": "1", "DISCORD_CLIENT_SECRET": "s",
                 "GUILD_ID": "1", "STAFF_ROLE_ID": "70, 71"}.items():
        monkeypatch.setenv(k, v)
    _, bot = make_bot(world, 1)
    bot.settings.staff_roles = config.load().staff_roles
    me = world.members[1]
    me.guild_permissions = SimpleNamespace(manage_channels=False)
    assert not bot.is_staff(me)
    for role in (70, 71):
        me.roles = [SimpleNamespace(id=role)]
        assert bot.is_staff(me)
    assert bot._admin_role() is None
    world.roles[70] = owner = object()
    assert bot._admin_role() is owner
    world.roles[71] = staff = object()
    assert bot._admin_role() is staff
    monkeypatch.setenv("STAFF_ROLE_ID", "Owner")
    with pytest.raises(SystemExit):
        config.load()


def test_match_is_told_about_a_sub(world):
    async def go():
        e, bot = make_bot(world, 6)
        q = e.create_queue("Q", {"team_size": 2, "ready_seconds": 60}, "1", world.home.id)
        for u in (1, 2, 3, 4):
            e.join(q, u)
        await drain(bot)
        e.join(q, 5)
        mid = e.active_match_of(1)["id"]
        room = world.get_channel(int(json.loads(e.match(mid)["discord"])["text"]))
        last = lambda: room.send.call_args.args[0]
        assert "dodged" not in last()
        e.ready(mid, 1)
        bot._click("4", ["decline", str(mid)], {})
        await drain(bot)
        assert "**P4** dodged. <@5> is in from the queue." in last()
        assert all(f"<@{u}>" in last() for u in (1, 2, 3, 5)) and "<@4>" not in last()
        shown = room.send.await_count
        e.ready(mid, 2)
        await drain(bot)
        assert room.send.await_count == shown  # said once
        e.substitute(mid, 3, 6, "1")
        await drain(bot)
        assert "<@6> is in for **P3**." in last() and "dodged" not in last()
    asyncio.run(go())


@pytest.mark.parametrize("found", [True, False, None])
def test_role_is_pinged_for_a_sub(world, found):
    async def go():
        e, bot = make_bot(world, 5)
        chat = world.add(discord.TextChannel, "chat")
        q = e.create_queue("6Mans", {"team_size": 2, "ping_role_id": "77", "ping_channel_id": chat.id}, "1", world.home.id)
        for u in (1, 2, 3, 4):
            e.join(q, u)
        await drain(bot)
        mid = e.active_match_of(1)["id"]
        room = world.get_channel(int(json.loads(e.match(mid)["discord"])["text"]))
        bot._click("4", ["decline", str(mid)], {})
        await drain(bot)
        asks = lambda: [m for m in chat.messages.values() if "needs 1 more player" in (m.get("content") or "")]
        assert not asks()  # a minute to come back first
        dm = world.members[4].send.await_args.args[0]
        assert "Didn't mean to?" in dm and f"<#{world.home.id}>" in dm
        real, late = e.clock, [58]
        e.clock = lambda: real() + late[0]
        bot.tick()
        await drain(bot)
        assert not asks()
        late[0] = 61
        bot.tick()
        await drain(bot)
        assert not any("needs 1 more" in (m.get("content") or "") for m in world.home.messages.values())
        (ask,) = asks()
        assert ask["content"].startswith("<@&77> **6Mans** match #1") and ask["allowed_mentions"].roles[0].id == 77
        assert "**P4** dodged and nobody's waiting" in room.send.call_args.args[0]
        assert "Open spot" in room.send.call_args.kwargs["embed"].description
        e.ready(mid, 1)
        await drain(bot)
        assert len(asks()) == 1  # asked once
        if found is None:
            e.set_result(mid, None, "1")
        elif found:
            e.join(q, 5)
        else:
            now = e.clock()
            e.clock = lambda: now + 301
            e.tick()
        await drain(bot)
        assert not asks()
        if found:
            assert "<@5> is in for **P4**." in room.send.call_args.args[0]
    asyncio.run(go())


def test_lobby_details_are_sent_once_to_each_player(world):
    async def go():
        e, bot = make_bot(world, 3)
        q = e.create_queue("Duel", {"team_size": 1, "ready_seconds": 0}, "1", world.home.id)
        world.members[2].send.side_effect = discord.Forbidden(response(403), "no DMs")
        for u in (1, 2):
            e.join(q, u)
        mid = e.active_match_of(1)["id"]
        await drain(bot)
        lobby = json.loads(e.match(mid)["data"])["lobby"]
        said = world.members[1].send.await_args.args[0]
        assert f"`{lobby['name']}`" in said and f"`{lobby['password']}`" in said and "match #1" in said and "Results are due <t:" in said
        assert ("You make" in said) == (next(p["user_id"] for p in e.players(mid) if p["team"] == 0) == "1")
        e.substitute(mid, 2, 3, "1")
        e.vote(mid, 1, "winner", "0")
        await drain(bot)
        assert [world.members[u].send.await_count for u in (1, 2, 3)] == [1, 1, 1]
        e.set_result(mid, None, "1")
        e.update_queue(q, "1", config={"lobby_details": False})
        for u in (1, 3):
            e.join(q, u)
        await drain(bot)
        assert world.members[1].send.await_count == 1
    asyncio.run(go())


def test_other_bots_do_not_move_the_join_panel(world, monkeypatch):
    async def go():
        e, bot = make_bot(world, 1)
        e.create_queue("A", {"team_size": 1}, "1", world.home.id)
        await drain(bot)
        monkeypatch.setattr(Server, "user", SimpleNamespace(id=99))
        await bot.message(SimpleNamespace(channel=world.home, author=SimpleNamespace(bot=True, id=5), guild=world))
        assert not bot.sinking
        await bot.message(SimpleNamespace(channel=world.home, author=SimpleNamespace(bot=True, id=99), guild=world))
        assert bot.sinking
    asyncio.run(go())


def test_1v1_needs_no_voice_and_moves_nobody(world):
    async def go():
        e, bot = make_bot(world, 2)
        lobby, yap = world.add(discord.VoiceChannel, "Lobby"), world.add(discord.VoiceChannel, "Yap")
        q = e.create_queue("1s", {"team_size": 1, "best_of": 1, "ready_seconds": 0, "lobby_channel_id": lobby.id}, "1", world.home.id)
        rooms = lambda: [c.name for c in world.channels.values() if isinstance(c, discord.VoiceChannel)]
        before = rooms()
        for here in ((), (1,), (1, 2)):  # nobody, one or both in voice: it starts either way
            for u in here:
                connect(world, u, yap)
            e.join(q, 1)
            e.join(q, 2)
            mid = e.active_match_of(1)["id"]
            assert e.match(mid)["phase"] == "live"
            await drain(bot)
            assert any(c.name == f"match-{mid}" for c in world.channels.values()) and rooms() == before
            e.set_result(mid, 0, "1")
            await drain(bot)
            assert all(where(world, u) == "Yap" for u in here)
        for u in (1, 2):
            world.members[u].move_to.assert_not_awaited()
    asyncio.run(go())


def test_no_ping_when_the_dodger_comes_back(world):
    async def go():
        e, bot = make_bot(world, 2)
        q = e.create_queue("1s", {"team_size": 1, "ping_role_id": "77"}, "1", world.home.id)
        e.join(q, 1)
        e.join(q, 2)
        await drain(bot)
        room = world.get_channel(int(json.loads(e.match(1)["discord"])["text"]))
        assert "Didn't mean to?" in bot._click("2", ["decline", "1"], {})
        await drain(bot)
        assert "match #1 is on" in bot._click("2", ["join", str(q)], {})
        await drain(bot)
        assert "<@2> is back" in room.send.call_args.args[0]
        real = e.clock
        e.clock = lambda: real() + 61
        bot.tick()
        await drain(bot)
        assert not any("needs 1 more" in (m.get("content") or "") for m in world.home.messages.values()) and e.dodges(2) == 0
        assert "Didn't mean to?" not in bot._click("2", ["decline", "1"], {})
    asyncio.run(go())


def test_need_asks_in_the_ping_channel(world):
    async def go():
        e, bot = make_bot(world, 1)
        chat = world.add(discord.TextChannel, "chat")
        q = e.create_queue("Q", {"team_size": 1, "ping_role_id": "77", "ping_channel_id": chat.id}, "1", world.home.id)
        e.join(q, 1)
        i = interaction(world, 1)
        await command(bot, "need").callback(i, None)
        (ask,) = chat.messages.values()
        assert "<@&77>" in ask["content"] and ask["view"].children[0].custom_id == f"iq:join:{q}"
        bot.pinged.clear()
        chat.send.side_effect = discord.Forbidden(response(403), "no access")
        before = len(world.home.messages)
        await command(bot, "need").callback(i, None)  # a channel the bot can't use doesn't lose the ping
        assert len(world.home.messages) == before + 1
    asyncio.run(go())


def test_ping_button_has_a_cooldown(world):
    async def go():
        e, bot = make_bot(world, 3)
        chat = world.add(discord.TextChannel, "chat")
        q = e.create_queue("6Mans", {"team_size": 2, "ping_role_id": "77", "ping_channel_id": chat.id}, "1", world.home.id)
        plain = e.create_queue("Plain", {"team_size": 2}, "1", world.home.id)
        await drain(bot)
        labels = lambda qid: [b.custom_id for m in world.home.messages.values() for b in m["view"].children if (b.custom_id or "").endswith(f":{qid}")]
        assert f"iq:ping:{q}" in labels(q) and f"iq:ping:{plain}" not in labels(plain)  # no role, no button

        async def click(uid):
            i = interaction(world, uid)
            i.type, i.data = discord.InteractionType.component, {"custom_id": f"iq:ping:{q}"}
            await bot.pressed(i)
            return i.response.send_message.call_args.args[0]
        assert "Join the queue first" in await click(1) and not chat.messages
        e.join(q, 1)
        e.join(q, 2)
        chat.send.side_effect, works = discord.HTTPException(response(500), "down"), chat.send.side_effect
        assert "went wrong" in await click(1)  # a ping that failed doesn't start the wait
        chat.send.side_effect = works
        assert f"<#{chat.id}>" in await click(1)
        (ping,) = chat.messages.values()
        assert "<@&77>" in ping["content"] and "needs **2 more**" in ping["content"]
        assert "ping again <t:" in await click(2) and len(chat.messages) == 1  # one wait for the whole queue
        bot.pinged[q] -= 901
        assert "Pinged" in await click(2) and len(chat.messages) == 2
    asyncio.run(go())


@pytest.mark.parametrize("open_lobby", [True, False])
def test_match_voice_is_seen_by_whoever_sees_the_lobby_but_only_players_join(world, open_lobby):
    async def go():
        e, bot = make_bot(world, 4)
        lobby = world.add(discord.VoiceChannel, "Lobby")
        lobby.permissions_for.side_effect = lambda who: SimpleNamespace(view_channel=open_lobby or who is not world.default_role)
        q = e.create_queue("Q", {"team_size": 2, "team_mode": "random", "ready_seconds": 0, "lobby_channel_id": lobby.id}, "1", world.home.id)
        for i in range(1, 5):
            connect(world, i, lobby)
            e.join(q, i)
        await drain(bot)
        e.start_now(1)
        await drain(bot)
        assert world.made_voice.call_count == 2
        for call in world.made_voice.call_args_list:
            rules = call.kwargs["overwrites"]
            assert rules[world.default_role].view_channel is (True if open_lobby else None)
            assert rules[world.default_role].connect is False
            assert sum(o.connect is True for who, o in rules.items() if who in world.members.values()) == 2
    asyncio.run(go())


NEWS = "# Changelog\n\nIntro.\n\n## January 2: Lab\n\n- **One.** See the [FAQ](/docs/faq).\n- No title.\n- **Two.** Text.\n\n## January 1: old\n\n- **Old.** Text.\n"


def test_whats_new_is_posted_once_in_the_changelog_channel():
    from inhouse import news
    engine, guild = Engine(":memory:"), Guild()
    server = SimpleNamespace(engine=engine, guild=guild, link=lambda path="": f"https://x.com{path}")
    assert asyncio.run(news.post(server, NEWS)) == 0                       # no such channel yet, and nothing is marked as posted
    channel = guild.add(discord.TextChannel, "📢-change-log")
    assert asyncio.run(news.post(server, NEWS)) == 0 and not channel.messages    # off until it's switched on
    engine.set_meta("news_on", True)
    assert asyncio.run(news.post(server, NEWS)) == 2
    (sent,) = channel.messages.values()
    assert sent["embed"].description == "**One.** See the [FAQ](https://x.com/docs/faq).\n\n**Two.** Text." and sent["embed"].title == "What's new: Lab"
    assert asyncio.run(news.post(server, NEWS)) == 0 and len(channel.messages) == 1 and not guild.home.messages
    assert asyncio.run(news.post(server, NEWS.replace("- No", "- **Three.** More.\n- No"))) == 1
    channel.send.side_effect = discord.HTTPException(response(500), "down")
    more = NEWS.replace("- No", "- **Four.** More.\n- No")
    assert asyncio.run(news.post(server, more)) == 0 and "Four." not in engine.get_meta("news_told")   # tried again next time
    local = SimpleNamespace(engine=Engine(":memory:"), guild=guild, link=lambda path="": None)
    assert asyncio.run(news.post(local, NEWS)) == 0                        # never from someone's own computer


def test_the_changelog_page_has_something_to_post():
    from inhouse import news
    heading, entries = news.newest(news.PAGE.read_text(encoding="utf-8"))
    assert heading and len({t for t, _ in entries}) == len(entries) > 0
