"""Staff commands, automatic roles, names, pictures and scoreboard screenshots in Discord."""
import asyncio
import json
from functools import total_ordering
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import anthropic
import discord
import httpx2
import pytest

from inhouse import scoreboard
from inhouse.engine import QueueError
from inhouse.scoreboard import Board, Reader, interpret, table
from inhouse.staff_commands import Ask
from tests.test_bot import command, drain, interaction, make_bot, world  # noqa: F401
from test_bot import words

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


@total_ordering
class Role:
    def __init__(self, rid, place, **powers):
        self.id, self.place, self.name, self.mention, self.managed = rid, place, f"R{rid}", f"<@&{rid}>", False
        self.permissions = SimpleNamespace(**{p: powers.get(p, False) for p in (
            "administrator", "manage_guild", "manage_roles", "manage_channels", "ban_members", "kick_members",
            "moderate_members", "manage_messages", "manage_webhooks", "mention_everyone")})

    def is_default(self):
        return False

    def __lt__(self, other):
        return self.place < other.place


def ready(world, n=2, **cfg):
    e, bot = make_bot(world, n)
    q = e.create_queue("Sixes", {"team_size": n // 2, "team_mode": "random", "ready_seconds": 0, "best_of": 3, **cfg}, "1", world.home.id)
    for uid, m in world.members.items():
        m.nick, m.global_name, m.name, m.bot = None, f"P{uid}", f"p{uid}", False
        m.guild_permissions = SimpleNamespace(manage_channels=uid == 1)
        m.mention = f"<@{uid}>"
        m.display_name = f"P{uid}"
    return e, bot, q


def play(e, q, winner=0, n=2):
    for u in range(1, n + 1):
        e.join(q, u)
    mid = e.active_match_of(1)["id"]
    if e.match(mid)["phase"] == "teamvote":
        e.force(mid, "1")
    if winner is not None:
        e.set_result(mid, winner, "1")
    return mid


async def press(i, label, uid=None):
    """Press a button on the question that was just asked."""
    call = i.followup.send.call_args or i.response.send_message.call_args
    view = call.kwargs["view"]
    click = MagicMock()
    click.user, click.response.edit_message, click.response.send_message = uid or i.user, AsyncMock(), AsyncMock()
    if await view.interaction_check(click):
        await next(c for c in view.children if c.label == label).callback(click)
    return click


def test_result_change_asks_first(world):
    async def go():
        e, bot, q = ready(world)
        mid = play(e, q)
        before = {p["id"]: p["mmr"] for p in e.leaderboard(q)}
        i = interaction(world, 1)
        select = command(bot, "outcome").get_command("selectwinner").callback
        await select(i, 1, mid)
        text = i.response.send_message.call_args.kwargs["embed"].description
        assert "→" in text and "1-0 → 0-1" in text and "recalculates 1 match" in text
        assert {p["id"]: p["mmr"] for p in e.leaderboard(q)} == before
        await press(i, "Confirm", world.members[2])  # someone else's click does nothing
        assert e.match(mid)["winner"] == 0
        click = await press(i, "Cancel")
        assert "Nothing changed" in click.response.edit_message.call_args.kwargs["embed"].description and e.match(mid)["winner"] == 0
        for call in (lambda i: select(i, 1, mid), lambda i: command(bot, "result").callback(i, mid, "0"),
                     lambda i: command(bot, "cancel").callback(i, mid)):
            i = interaction(world, 1)
            await call(i)
            await press(i, "Confirm")
        assert e.match(mid)["phase"] == "cancelled"
        with pytest.raises(QueueError, match="match number"):
            await command(bot, "outcome").get_command("tie").callback(interaction(world, 1), None)
        view = Ask(bot, i, discord.Embed(), lambda: 1 / 0)
        i.edit_original_response = AsyncMock()
        await view.on_timeout()
        assert "Timed out" in i.edit_original_response.call_args.kwargs["embed"].description
    asyncio.run(go())


def test_replace_and_edit_commands(world):
    async def go():
        e, bot, q = ready(world, 4)
        for u in (5, 6):
            world.members[u] = world.members[1]
        e.upsert_user(9, "Nine")
        mid = play(e, q, n=4)
        i = interaction(world, 1)
        new = MagicMock(spec=discord.Member, id=9, bot=False, display_name="Nine", mention="<@9>")
        new.display_avatar.with_size.return_value.url = ""
        await command(bot, "outcome").get_command("replaceplayer").callback(i, mid, world.members[2], new)
        await press(i, "Confirm")
        assert "9" in e._ids(mid)
        i = interaction(world, 1)
        await command(bot, "editstats").callback(i, "mmr", "add", 50.0, None, None)
        old = {p["id"]: p["mmr"] for p in e.leaderboard(q)}
        await press(i, "Confirm")
        assert {p["id"]: p["mmr"] for p in e.leaderboard(q)} == {u: m + 50 for u, m in old.items()}
        with pytest.raises(QueueError, match="Give an amount"):
            await command(bot, "editstats").callback(i, "mmr", "add", None, None, None)
    asyncio.run(go())


def test_mmr_and_stats_commands(world):
    async def go():
        e, bot, q = ready(world)
        other = e.create_queue("Fours", {"team_size": 1}, "1")
        mmr, pools = command(bot, "mmr"), command(bot, "managestats")
        cfg = lambda: json.loads(e.queue(q)["config"])

        async def run(cmd, *args):
            i = interaction(world, 1)
            await cmd.callback(i, *args)
            return i.response.send_message.call_args
        await run(mmr.get_command("change"), 25, True, q)
        assert cfg()["mmr_change"] == 25 and cfg()["mmr_static"]
        shown = (await run(mmr.get_command("calculate"), "1000", "900", q)).kwargs["embed"]
        assert "**+25**" in shown.fields[0].value and "**-25**" in shown.fields[0].value
        await run(mmr.get_command("change"), 25, False, q)
        await run(mmr.get_command("variance"), 1600, q)
        assert "**+23**" in (await run(mmr.get_command("calculate"), "1100", "1000", q)).kwargs["embed"].fields[0].value
        with pytest.raises(QueueError, match="separated by commas"):
            await run(mmr.get_command("calculate"), "lots", "1", q)
        await run(mmr.get_command("start"), 700, q)
        await run(mmr.get_command("minimum"), 100, q)
        assert (cfg()["start_mmr"], cfg()["mmr_floor"]) == (700, 100)
        play(e, q)
        i = interaction(world, 1)
        await pools.get_command("link").callback(i, "sixes", other)
        await press(i, "Confirm")
        assert e.leaderboard(other) and "Fours" in (await run(pools.get_command("list"))).args[0]
        i = interaction(world, 1)
        await pools.get_command("unlink").callback(i, other)
        await press(i, "Confirm")
        i = interaction(world, 1)
        await pools.get_command("copy").callback(i, "Sixes", "Fours")
        assert not e.leaderboard(other)
        await press(i, "Confirm")
        assert e.leaderboard(other)[0]["mmr"] == e.leaderboard(q)[0]["mmr"]
        i = interaction(world, 1)
        await pools.get_command("serverwide").callback(i, "All")
        await press(i, "Confirm")
        assert e.leaderboard(q) == []
        info = words((await run(command(bot, "info"), q)).kwargs["embed"])
        assert "**Stats:** All" in info and "variance 1600" in info
    asyncio.run(go())


def test_help_fits_and_lists_nested_commands(world):
    async def go():
        _, bot, _ = ready(world)
        i = interaction(world, 1)
        await command(bot, "help").callback(i)
        pages = i.response.send_message.call_args.kwargs["embeds"] + [c.kwargs["embed"] for c in i.followup.send.call_args_list]
        assert all(len(p) <= 4096 for p in pages)
        text = "".join(p.description for p in pages)
        assert "/outcome autoresolution setup" in text and "/autoroles top" in text
    asyncio.run(go())


# ---------- roles, names and pictures ----------
def test_auto_roles(world):
    async def go():
        e, bot, q = ready(world)
        waiting, champ, boss = Role(70, 1), Role(71, 1), Role(72, 1, administrator=True)
        world.roles.update({70: waiting, 71: champ, 72: boss})
        world.me.top_role, world.me.guild_permissions = Role(1, 9), SimpleNamespace(manage_roles=True)
        world.members[1].top_role = Role(2, 5)
        roles, i = command(bot, "autoroles"), interaction(world, 1)
        await roles.get_command("inqueue").callback(i, waiting, None)
        await roles.get_command("top").callback(i, champ, 1, q, 1)
        for role, why in ((boss, "staff permissions"), (Role(5, 9), "above it"), (Role(6, 6), "above yours")):
            if role.id != 6:
                with pytest.raises(QueueError, match=why):
                    await roles.get_command("ingame").callback(i, role, None)
        world.owner_id = 99
        with pytest.raises(QueueError, match="above yours"):
            await roles.get_command("ingame").callback(i, Role(6, 6), None)
        e.join(q, 1)
        assert ("autoroles", 0) in bot.slow
        await bot._sync_autoroles()
        world.members[1].add_roles.assert_awaited_once()
        await bot._sync_autoroles()  # nothing left to do
        assert world.members[1].add_roles.await_count == 1
        e.leave(q, 1)
        play(e, q)
        await bot._sync_autoroles()
        world.members[1].remove_roles.assert_awaited_once()
        top = e.leaderboard(q)[0]["id"]
        assert e.role_holders() == {("71", top)}
        await roles.get_command("remove").callback(i, champ)
        await bot._sync_autoroles()
        assert not e.role_holders()
        world.members[2].add_roles.side_effect = discord.Forbidden(SimpleNamespace(status=403, reason=""), "no")
        e.join(q, 2)
        await bot._sync_autoroles()  # logged, not raised
        assert not e.role_holders()
    asyncio.run(go())


def test_mmr_in_names(world):
    async def go():
        e, bot, q = ready(world)
        world.owner_id = 99
        play(e, q)

        def rename(m):
            async def edit(nick, reason):
                m.nick = nick
                m.display_name = nick or m.global_name
            m.edit = AsyncMock(side_effect=edit)
        for m in world.members.values():
            rename(m)
        world.members[2].nick = world.members[2].display_name = "A very long nickname for a player"[:32]
        world.me.guild_permissions = SimpleNamespace(manage_nicknames=True)
        i = SimpleNamespace(user=world.members[1], channel_id=world.home.id, response=SimpleNamespace(
            send_message=AsyncMock(), is_done=lambda: False))
        for m in world.members.values():
            m.display_avatar.with_size.return_value.url = ""
        await command(bot, "ratinginname").callback(i, True, "[{mmr}]", "after", q)

        async def settle():
            bot._changed("user", "1")
            bot._changed("user", "2")
            while bot.slow:
                (kind, ident), _ = bot.slow.popitem()
                await bot.slow_jobs[kind](ident)
        await settle()
        mmr = {p["id"]: p["mmr"] for p in e.leaderboard(q)}
        assert world.members[1].nick == f"P1 [{mmr['1']}]"
        assert len(world.members[2].nick) <= 32 and world.members[2].nick.endswith(f"[{mmr['2']}]")
        bot.remember(world.members[1])
        assert e.user("1")["name"] == "P1"  # the site never shows the added part
        play(e, q)
        await settle()
        assert world.members[1].nick == f"P1 [{e.mmr(q, 1):.0f}]"
        world.members[1].nick = world.members[1].display_name = "Renamed"
        await settle()
        assert world.members[1].nick.startswith("Renamed [")
        await command(bot, "ratinginname").callback(i, False, "", "after", None)
        await settle()
        assert world.members[1].nick == "Renamed" and world.members[2].nick == "A very long nickname for a player"[:32]
        assert not e._all("SELECT * FROM nicknames")
        with pytest.raises(QueueError, match="needs {mmr}"):
            await command(bot, "ratinginname").callback(i, True, "hello", "after", q)
    asyncio.run(go())


def test_pictures_for_imported_players(world):
    async def go():
        e, bot, _ = ready(world)
        e._run("INSERT INTO users(id,name) VALUES('55','Old')")
        bot.fetch_user = AsyncMock(return_value=SimpleNamespace(display_avatar=SimpleNamespace(
            with_size=lambda n: SimpleNamespace(url=f"https://cdn.discordapp.com/x?size={n}"))))
        assert "55" in e.old_pictures(20)
        await bot._sync_picture("55")
        assert e.user_view("55")["avatar"].endswith("size=128") and "55" not in e.old_pictures(20)
        bot.fetch_user.side_effect = discord.NotFound(SimpleNamespace(status=404, reason=""), "gone")
        e._run("UPDATE users SET pictured=0")
        await bot._sync_picture("55")
        assert e.user_view("55")["avatar"] and "55" not in e.old_pictures(20)
    asyncio.run(go())


def test_role_requirement(world):
    async def go():
        e, bot, q = ready(world, 4)
        role = Role(80, 1)
        world.roles[80] = role
        i = interaction(world, 1)
        await command(bot, "rolerequirement").get_command("add").callback(i, role, None)
        with pytest.raises(QueueError, match="You need \\*\\*R80\\*\\* to join"):
            await command(bot, "join").callback(i, None)
        world.members[1].roles = [role]
        e.invite(1, 2)
        e.accept(1, 2)
        with pytest.raises(QueueError, match="P2 needs"):
            await command(bot, "join").callback(i, None)
        world.members[2].roles = [role]
        await command(bot, "join").callback(i, None)
        assert len(e.entries(q)) == 2
        await command(bot, "rolerequirement").get_command("remove").callback(i, role, None)
        await bot.check_roles(q, 3)
    asyncio.run(go())


# ---------- scoreboards ----------
def board(winner="blue", rows=((1, "blue"), (2, "orange")), goals=(3, 1), **kw):
    return Board(**{"is_scoreboard": True, "finished": True, "blue_goals": goals[0], "orange_goals": goals[1], "winner": winner,
                    "rows": [{"name": f"p`{n}", "team": t, "player": n, "score": 300 + (n or 0), "goals": 1, "assists": 0, "saves": 2,
                              "shots": 3} for n, t in rows], **kw})


PLAYERS = [{"id": "1", "name": "P1", "team": 0}, {"id": "2", "name": "P2", "team": 1}]


def test_interpret():
    r = interpret(board(), PLAYERS, "x")
    assert (r["winner"], r["score"], r["swapped"]) == (0, [3, 1], False) and r["stats"]["1"]["score"] == 301
    r = interpret(board(rows=((1, "orange"), (2, "blue"))), PLAYERS, "x")  # they swapped sides in game
    assert (r["winner"], r["score"], r["swapped"], r["rows"][0]["team"]) == (1, [1, 3], True, 0)
    r = interpret(board("none", rows=((1, "blue"), (1, "orange"), (9, "blue"), (None, "orange"))), PLAYERS, "x")
    assert r["winner"] == 0 and list(r["stats"]) == ["1"] and [x["id"] for x in r["rows"]] == ["1", None, None, None]
    assert interpret(board("none", goals=(1, 1)), PLAYERS, "x")["winner"] is None
    assert "`" not in table(r)
    for bad, why in ((board(is_scoreboard=False), "doesn't look like"), (board(finished=False), "doesn't look finished")):
        with pytest.raises(QueueError, match=why):
            interpret(bad, PLAYERS, "x")


def fake_claude(status=200, stop="end_turn", text=None, seen=None):
    def handle(request):
        if seen is not None:
            seen.append((request, json.loads(request.content)))
        if status != 200:
            return httpx2.Response(status, json={"type": "error", "error": {"type": "x", "message": "no"}})
        return httpx2.Response(200, json={"id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": stop,
                                         "stop_sequence": None, "usage": {"input_tokens": 9, "output_tokens": 9},
                                         "content": [{"type": "text", "text": text or board().model_dump_json()}]})
    return anthropic.AsyncAnthropic(api_key="test", max_retries=0, http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handle)))


@pytest.mark.parametrize("model", ["claude-opus-5-6", "claude-haiku-5-5"])
def test_reader_request(model):
    async def go():
        seen, r = [], Reader("k", model)
        r.client = fake_claude(seen=seen)
        assert (await r.read(PNG, PLAYERS, "Names have clan tags"))["winner"] == 0
        request, body = seen[0]
        assert body["model"] == model and body["output_config"]["effort"] == "low" and body["output_config"]["format"]["type"] == "json_schema"
        assert ("fallbacks" in body) == ("opus" in model) and "thinking" not in body and "temperature" not in body
        image, ask = body["messages"][0]["content"]
        assert image["source"]["media_type"] == "image/png" and "clan tags" in ask["text"] and '"P2"' in ask["text"]
        for client, why in ((fake_claude(401), "key was refused"), (fake_claude(429), "Too many"), (fake_claude(500), "right now"),
                            (fake_claude(stop="refusal"), "couldn't read"), (fake_claude(text="{"), "couldn't read"),
                            (fake_claude(stop="max_tokens"), "couldn't read")):
            r.client = client
            with pytest.raises(QueueError, match=why):
                await r.read(PNG, PLAYERS)
    asyncio.run(go())
    with pytest.raises(QueueError, match="isn't set up"):
        asyncio.run(Reader("", model).read(PNG, PLAYERS))


def picture(data=PNG, kind="image/png", size=None):
    return SimpleNamespace(filename="shot.png", content_type=kind, width=1920, height=1080, size=size or len(data), read=AsyncMock(return_value=data))


def test_fetch_checks_pictures():
    r = Reader("k", "m")
    assert asyncio.run(r.fetch(picture())) == PNG
    for bad in (picture(b"nope"), picture(kind="text/plain")):
        with pytest.raises(QueueError):
            asyncio.run(r.fetch(bad))
    assert scoreboard.picture_type(b"RIFF1234WEBPxx") == "image/webp"


def test_screenshots_in_a_match_channel(world):
    async def go():
        e, bot, q = ready(world, 2, scoreboards=True, scoreboard_votes=2)
        bot.reader = Reader("k", "claude-opus-5-6")
        bot.reader.client = fake_claude()
        mid = play(e, q, None)
        for uid, team in (("1", 0), ("2", 1)):
            e._run("UPDATE match_players SET team=?, slot=? WHERE match_id=? AND user_id=?", team, team, mid, uid)
        await drain(bot)
        channel = world.get_channel(int(json.loads(e.match(mid)["discord"])["text"]))
        assert "post a picture of the scoreboard" in words(list(channel.messages.values())[-1]["embed"])

        async def share(uid, shots=1):
            full = SimpleNamespace(id=1, author=world.members[uid], guild=world, channel=channel, reply=AsyncMock(),
                                   attachments=[picture(PNG + bytes([uid, shots]))] * shots)
            channel.fetch_message = AsyncMock(return_value=full)
            await bot.message(SimpleNamespace(id=1, author=world.members[uid], guild=world, channel=channel, attachments=[]))
            return full.reply
        assert not (await share(2, 0)).called  # ordinary chat
        shown = (await share(2)).call_args.kwargs
        assert "Blue Team won 3-1" in shown["embed"].title and "301" in shown["embed"].description

        async def vote(uid, choice, view):
            i = MagicMock(spec=discord.Interaction)
            i.type, i.guild_id, i.user = discord.InteractionType.component, 1, world.members[uid]
            i.user.display_avatar.with_size.return_value.url = ""
            i.data = {"custom_id": next(b.custom_id for b in view.children if b.custom_id.endswith(choice))}
            i.response = MagicMock(edit_message=AsyncMock(), send_message=AsyncMock())
            await bot.pressed(i)
            return i.response
        r = await vote(1, "yes", shown["view"])  # player 1 is staff, but a player here, so has one vote
        assert "(1/2)" in r.edit_message.call_args.kwargs["view"].children[0].label
        r = await vote(2, "yes", shown["view"])
        assert "Series: Blue 1 - 0" in r.edit_message.call_args.kwargs["embed"].footer.text
        r = await vote(2, "yes", shown["view"])
        assert "any more" in r.send_message.call_args.args[0]
        assert "already counted" in (await share(2)).call_args.kwargs["content"]
        bot.reader.client = fake_claude(text=board(goals=(5, 0), rows=((1, "blue"),)).model_dump_json())
        shown = (await share(1)).call_args.kwargs  # staff's own picture only needs staff
        assert "staff" in shown["embed"].footer.text
        await vote(1, "yes", shown["view"])
        assert (e.match(mid)["phase"], e.match(mid)["winner"]) == ("done", 0)
        assert e.match_view(e.match(mid))["score"] == [2, 0]
    asyncio.run(go())


def test_autoresolution_commands(world):
    async def go():
        e, bot, q = ready(world)
        auto, i = command(bot, "outcome").get_command("autoresolution"), interaction(world, 1)
        cfg = lambda: json.loads(e.queue(q)["config"])
        with pytest.raises(QueueError, match="API key"):
            await auto.get_command("toggle").callback(i, True, None)
        bot.reader = Reader("k", "claude-opus-5-6")
        bot.reader.client = fake_claude()
        await auto.get_command("setup").callback(i, picture(), None)
        assert not cfg()["scoreboards"]
        await press(i, "Confirm")
        assert cfg()["scoreboards"]
        await auto.get_command("guidance").callback(i, "x" * 1500, None)
        assert len(cfg()["scoreboard_hint"]) == 1500
        await auto.get_command("clearguidance").callback(i, None)
        await auto.get_command("votes").callback(i, 3, None)
        await auto.get_command("toggle").callback(i, False, None)
        assert (cfg()["scoreboard_hint"], cfg()["scoreboard_votes"], cfg()["scoreboards"]) == ("", 3, False)
    asyncio.run(go())
