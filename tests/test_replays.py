"""Replays and report cards."""
import asyncio
import io
import itertools
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from inhouse import card, replay
from inhouse.engine import Engine, QueueError
from tests.test_bot import drain, world  # noqa: F401
from tests.test_corrections import live, play, quiet
from tests.test_staff import command, interaction, ready
from tests.test_staff import play as play_here
from tests.test_web import Bridge, FakeDemo, create_app, run, settings, signed_in

NOW = 1_800_000_000


@pytest.fixture
def e():
    class Clock:
        now = NOW

        def __call__(self):
            return self.now
    eng = Engine(clock=Clock())
    for i in range(1, 14):
        eng.upsert_user(i, f"Player{i:02}")
    return eng


def names(e, mid):
    return {p["name"]: p["team"] for p in e.match_view(e.match(mid))["players"]}


def props(teams, score=(3, 1), guid="A1", at=NOW + 60, **kw):
    """What rrrocket gives for a game between {name: team}."""
    return {"Team0Score": score[0], "Team1Score": score[1], "MatchGUID": guid, "MatchStartEpoch": str(at),
            "TotalSecondsPlayed": 301.5, "PlayerStats": [
                {"Name": n, "Team": t, "Score": 100 + i, "Goals": i % 3, "Assists": 1, "Saves": 2, "Shots": 4, "bBot": False}
                for i, (n, t) in enumerate(teams.items())], **kw}


def add(e, mid, uid=1, teams=None, staff=False, **kw):
    r = replay.interpret(props(teams or names(e, mid), **kw), e.match_view(e.match(mid))["players"])
    return e.add_replay(mid, uid, r, staff)


def test_names_are_matched_loosely_but_not_wrongly():
    people = [{"id": "1", "name": "Pike", "ign": "xX Pìke Xx", "team": 0}, {"id": "2", "name": "Wolf", "ign": "", "team": 0},
              {"id": "3", "name": "Al", "ign": "", "team": 1}, {"id": "4", "name": "Bo", "ign": "", "team": 1}]
    found = replay.match_names(["XXPIKEXX", "[MLE] wolf", "Alfred", "bo"], people)
    assert {i: p["id"] for i, p in found.items()} == {0: "1", 1: "2", 3: "4"}
    r = replay.interpret(props({"XXPIKEXX": 1, "wolf": 1, "Alfred": 0, "bo": 0}, (0, 2)), people)
    assert r["swapped"] and r["score"] == [2, 0] and r["winner"] == 0 and r["sure"]  # Alfred is worked out
    r = replay.interpret(props({"XXPIKEXX": 0, "a": 0, "b": 1, "c": 1}), people)
    assert (r["fits"], r["sure"]) == (2, False)
    r = replay.interpret(props({"wolf": 0, "bo": 1}, (0, 2), bForfeit=True, WinningTeam=0), people)
    assert r["winner"] == 0


def test_odd_replays_are_refused(monkeypatch):
    for bad in ({}, {"PlayerStats": []}, {**props({"a": 0}), "MatchGUID": "", "Id": ""}, {**props({"a": 0}), "MatchGUID": '"%'},
                {**props({"a": 0}), "Team0Score": "x"}, {"PlayerStats": [{"Team": 0}], "Id": "A"}):
        with pytest.raises(QueueError):
            replay.interpret(bad, [])
    with pytest.raises(QueueError, match="too big"):
        monkeypatch.setattr(replay, "parser", lambda: "x")
        replay.parse(b"0" * (replay.BIGGEST + 1))
    monkeypatch.setattr(replay, "parser", lambda: None)
    with pytest.raises(QueueError, match="isn't set up"):
        replay.parse(b"")


@pytest.mark.skipif(not replay.parser(), reason="rrrocket isn't installed")
def test_the_real_parser_refuses_other_files():
    for junk in (b"", b"hello", bytes(5000), b"\xff" * 5000):
        with pytest.raises(QueueError, match="couldn't read"):
            replay.parse(junk)


def test_replays_score_a_live_series(e):
    mid = live(e, quiet(e, best_of=3))
    assert add(e, mid, guid="A1", at=NOW + 60) == "counted"
    with pytest.raises(QueueError, match="already counted"):
        add(e, mid, guid="A1")
    with pytest.raises(QueueError, match="wasn't played during"):
        add(e, mid, guid="A0", at=NOW - 4000, score=(5, 0))
    with pytest.raises(QueueError, match="tied"):
        add(e, mid, guid="A2", score=(2, 2))
    with pytest.raises(QueueError, match="Only 0 of the 4 .*/ign"):
        add(e, mid, guid="A2", teams={"x1": 0, "x2": 0, "x3": 1, "x4": 1})
    with pytest.raises(QueueError, match=f"wasn't played during match #{mid}. It might be from another match") as error:
        add(e, mid, guid="A0", at=NOW - 4000, teams={"x1": 0, "x2": 0, "x3": 1, "x4": 1})  # its time says more than its names
    assert "/ign" not in str(error.value)
    with pytest.raises(QueueError, match="not in this match"):
        add(e, mid, 13, guid="A2")
    assert add(e, mid, guid="A2", score=(6, 0), at=NOW + 500, TotalSecondsPlayed=100) == "ask"
    assert e.match(mid)["phase"] == "live"
    assert add(e, mid, guid="A3", score=(4, 0), at=NOW + 900) == "counted"
    m = e.match_view(e.match(mid))
    assert (m["phase"], m["winner"], m["score"]) == ("done", 0, [2, 0]) and m["card"] and m["replays"]  # team 1 may have won a game too
    with pytest.raises(QueueError, match="already in"):
        add(e, mid, guid="A4", at=NOW + 950, score=(9, 0))


def test_replays_after_a_vote_only_add_stats(e):
    q = quiet(e, best_of=3)
    mid = live(e, q)
    e.clock.now += 2000
    for p in e.players(mid):
        if e.match(mid)["phase"] == "live":
            e.vote(mid, p["user_id"], "winner", "1")
    before = {u["id"]: (u["mmr"], u["wins"], u["losses"]) for u in e.leaderboard(q)}
    m = e.match_view(e.match(mid))
    assert m["phase"] == "done" and m["card"] is None and m["replays"]
    assert add(e, mid, guid="C3", score=(0, 2), at=NOW + 900) == "counted"
    with pytest.raises(QueueError, match="after|during"):
        add(e, mid, guid="C9", score=(0, 7), at=NOW + 90000)
    first = e.match_view(e.match(mid))["card"]
    assert add(e, mid, guid="C1", score=(1, 0), at=NOW + 100) == "counted"
    with pytest.raises(QueueError, match="doesn't fit the result"):
        add(e, mid, guid="C2", score=(4, 0), at=NOW + 500)
    assert add(e, mid, guid="C2", score=(1, 3), at=NOW + 500) == "counted"
    m = e.match_view(e.match(mid))
    assert [g["score"] for g in m["games"]] == [[1, 0], [1, 3], [0, 2]] and m["score"] == [1, 2] and m["card"] != first
    assert {u["id"]: (u["mmr"], u["wins"], u["losses"]) for u in e.leaderboard(q)} == before
    assert [r["n"] for r in e._all("SELECT count(*) n FROM game_stats WHERE match_id=? GROUP BY game", mid)] == [len(m["players"])] * 3
    e.undo_game(mid, "9")
    assert len(e.match_view(e.match(mid))["games"]) == 2 and e.match(mid)["winner"] == 1
    e.clock.now += 8 * 86400
    assert not e.match_view(e.match(mid))["replays"]
    with pytest.raises(QueueError, match="for a week after"):
        add(e, mid, guid="C5", score=(1, 3), at=NOW + 1100)


def test_a_replay_counts_for_one_match_and_can_be_turned_off(e):
    q = quiet(e, best_of=1)
    first = live(e, q)
    teams = names(e, first)
    add(e, first, guid="D1")
    second = live(e, q)
    with pytest.raises(QueueError, match=f"already counted for match #{first}"):
        add(e, second, teams=teams, guid="D1")
    e.update_queue(q, "1", config={"replays": False})
    with pytest.raises(QueueError, match="Replays are off"):
        add(e, second, guid="D2")


def test_a_replay_settles_the_same_game_from_a_screenshot(e):
    mid = live(e, quiet(e, best_of=3, scoreboards=True))
    r = replay.interpret(props(names(e, mid)), e.match_view(e.match(mid))["players"])
    shot = {**r, "picture": "abc", "stats": dict(list(r["stats"].items())[:3])}
    del shot["replay"]
    n = e.offer_game(mid, 1, shot)
    assert e.add_replay(mid, 1, r) == "counted"
    with pytest.raises(QueueError, match="any more"):
        e.vote_game(mid, 1, n, True)
    with pytest.raises(QueueError, match="already counted"):
        e.offer_game(mid, 1, shot)


@pytest.mark.parametrize("size", [1, 2, 3, 4, 8])
def test_cards_draw_for_every_size(size):
    from PIL import Image
    odd = ["Привет", "🔥🔥", "", "a" * 60, "龙王", "Wolf"]
    people = [{"id": str(i), "name": (odd * 3)[i], "team": i % 2, "mmr": 1000, "after": None if i == 0 else 1009, "delta": None if i == 0 else 9,
               "game_stats": None if i == 1 else dict(score=9999, goals=1, assists=2, saves=3, shots=4)} for i in range(size * 2)]
    m = {"id": 7, "queue": "Q" * 50, "players": people, "winner": 1, "score": None, "best_of": 7, "mvp": "1",
         "games": [{"winner": 1, "score": [0, 3], "stats": {"0": {"score": 500}}}, *[{"winner": 1, "score": [0, 3]}] * 6]}
    assert Image.open(io.BytesIO(card.draw(m, "Server", "6mans.com"))).width == max(card.W, 400 + 248 * size)


def test_card_headlines():
    say = lambda winner, best_of, games, score=None: card.headline(
        {"winner": winner, "best_of": best_of, "score": score, "games": [{"winner": int(b > a), "score": [a, b]} for a, b in games]})
    assert say(1, 3, [(5, 6), (3, 2), (2, 5)]) == ([1, 2], "ORANGE TEAM WINS 2-1", False)
    assert say(0, 1, [(4, 2)]) == ([4, 2], "BLUE TEAM WINS", False)
    assert say(-1, 2 + 1, [(4, 2), (1, 2)]) == ([1, 1], "IT'S A TIE", False)
    assert say(1, 3, [(3, 2)]) == (["L", "W"], "ORANGE TEAM WINS", True)  # only the game they lost was added
    assert say(1, 3, [(2, 3)]) == (["L", "W"], "ORANGE TEAM WINS", True)
    assert say(1, 3, [(2, 3)], [1, 2]) == ([1, 2], "ORANGE TEAM WINS 2-1", True)


def test_website_takes_replays_and_shows_the_card(e, monkeypatch):
    async def go():
        q = quiet(e, best_of=1)
        mid = live(e, q)
        app = create_app(e, Bridge(), settings(), demo=FakeDemo())
        c, teams = await signed_in(app, "2"), names(e, mid)
        monkeypatch.setattr(replay, "parse", lambda data: props(teams, guid=data.decode()))
        url = f"/api/matches/{mid}"
        assert (await c.get(url + "/card.png")).status_code == 404
        big = await c.post(url + "/replays", content=b"x" * (replay.BIGGEST + 1))
        assert big.status_code == 409 and "too big" in big.json()["error"]
        teams = {("odd" + str(i) if i < 2 else n): t for i, (n, t) in enumerate(sorted(names(e, mid).items(), key=lambda x: x[1]))}
        r = await c.post(url + "/replays", content=b"E0")
        assert r.status_code == 409
        teams = names(e, mid)
        assert (await c.post(url + "/replays", content=b"E1")).json() == {"winner": 0, "score": [3, 1]}
        got = await c.get(url + "/card.png")
        assert got.headers["content-type"] == "image/png" and got.content[:4] == b"\x89PNG"
        from tests.test_web import client
        assert (await client(app).get(url + "/card.png")).status_code == 401
        assert (await client(app).post(url + "/replays", content=b"E2")).status_code == 401
    run(go())


def test_revert_and_restore(e):
    q = quiet(e, best_of=3)
    table = lambda: {u["id"]: (u["mmr"], u["wins"], u["losses"]) for u in e.leaderboard(q)}
    play(e, q, 0)
    first = table()
    mid = live(e, q)
    add(e, mid, guid="F1")
    add(e, mid, guid="F2", at=NOW + 500, score=(2, 0))
    after = table()
    e.revert(mid, "1")
    m = e.match_view(e.match(mid))
    assert (m["phase"], m["reverted"], m["card"], m["reason"]) == ("cancelled", True, None, "Reverted by staff") and table() == first
    with pytest.raises(QueueError, match="already been reverted"):
        e.revert(mid, "1")
    e.restore(mid, "1")
    m = e.match_view(e.match(mid))
    assert (m["phase"], m["score"], m["reverted"]) == ("done", [2, 0], False) and m["card"] and table() == after
    with pytest.raises(QueueError, match="isn't reverted"):
        e.restore(mid, "1")
    with pytest.raises(QueueError, match="isn't finished"):
        e.revert(live(e, q), "1")


def test_player_cards_rate_consistency_from_finished_games(e):
    q = quiet(e, best_of=3)
    play(e, q, 0)
    now = live(e, q)
    one, two, *rest = (p["user_id"] for p in e.players(now))
    done = e._one("SELECT id FROM matches WHERE phase='done'")["id"]
    score = lambda uid, mid, game, points: e._run("INSERT INTO game_stats VALUES(?,?,?,?,?,?,?,?)", mid, game, uid, points, 1, 0, 2, 3)
    for game, points in enumerate((200, 400)):
        score(one, done, game, points)
    score(one, now, 0, 9000)  # the match being played doesn't count yet
    cards = e.player_cards(e.match(now))
    assert set(cards["players"]) == {one, two, *rest} and cards["field"]["goals"] == 1
    assert (cards["players"][one]["consistency"], cards["players"][one]["replays"], cards["players"][one]["games"]) == (None, 2, 1)
    assert cards["players"][two]["avg"] is None
    score(one, done, 2, 300)
    seen = e.player_cards(e.match(now))["players"][one]
    assert seen["avg"]["score"] == 300 and seen["consistency"] == 78  # 67 points either side of 300, on average


def test_replays_cards_and_revert_in_discord(world, monkeypatch):  # noqa: F811
    async def go():
        e, bot, q = ready(world, 2, best_of=3)
        mid = play_here(e, q, None)
        await drain(bot)
        teams = {p["name"]: p["team"] for p in e.match_view(e.match(mid))["players"]}
        assert set(teams) == {"P1", "P2"} or len(teams) == 2
        started = int(e.match(mid)["created_at"]) + 5
        monkeypatch.setattr(replay, "parser", lambda: "x")
        monkeypatch.setattr(replay, "parse", lambda data: props(teams, (3, 0), data.decode(), started + int(data[1:])))
        file = lambda name: SimpleNamespace(filename=f"{name}.replay", size=9, read=AsyncMock(return_value=name.encode()))
        result = lambda: [m for m in world.home.messages.values() if m.get("embed") and " won · " in (m["embed"].title or "")
                          or m.get("embed") and "Cancelled" in (m["embed"].description or "")][-1]

        async def click(uid, what):
            i = MagicMock(spec=discord.Interaction)
            i.type, i.guild_id, i.user = discord.InteractionType.component, 1, world.members[uid]
            i.user.display_avatar.with_size.return_value.url = ""
            i.data = {"custom_id": f"iq:{what}:{mid}"}
            i.response = MagicMock(send_modal=AsyncMock(), send_message=AsyncMock(), edit_message=AsyncMock())
            await bot.pressed(i)
            return i
        form = (await click(2, "replays")).response.send_modal.call_args.args[0]
        assert form.to_dict()["components"][0]["component"]["max_values"] == 3
        # Submitting works from what Discord sends alone, so a restart while the window is open loses nothing.
        monkeypatch.setattr(discord.Attachment, "read", AsyncMock(side_effect=discord.HTTPException(MagicMock(status=500, reason=""), "x")))
        sent = MagicMock(spec=discord.Interaction)
        sent.type, sent.user, sent._state = discord.InteractionType.modal_submit, world.members[2], MagicMock()
        sent.data = {"custom_id": form.custom_id, "components": [], "resolved": {"attachments": {str(n): {
            "id": str(n), "size": 9, "filename": name, "url": "u", "proxy_url": "u"} for n, name in ((1, "a.replay"), (2, "b.txt"))}}}
        sent.response, sent.followup = MagicMock(defer=AsyncMock()), MagicMock(send=AsyncMock())
        await bot.pressed(sent)
        sent.response.defer.assert_awaited_once()
        said = sent.followup.send.call_args.kwargs["content"]
        assert "`a.replay`: Discord wouldn't let me download it" in said and "`b.txt`: That isn't a .replay file" in said
        channel = world.get_channel(int(json.loads(e.match(mid)["discord"])["text"]))
        full = SimpleNamespace(attachments=[file("G2"), file("G1"), SimpleNamespace(filename="x.txt")], author=world.members[2], reply=AsyncMock())
        channel.fetch_message = AsyncMock(return_value=full)
        await bot.message(SimpleNamespace(id=1, author=world.members[2], guild=world, channel=channel, attachments=[]))
        said = full.reply.call_args.kwargs["content"]
        assert said.count("✅ Blue Team won 3-0") == 2 and "report card" in said and e.match(mid)["phase"] == "done"
        await drain(bot)
        shown = result()
        assert shown["file"].filename == f"report-card-{mid}.png" and "Revert" in [b.label for b in shown["view"].children]
        said = (await click(2, "revert")).response.send_message
        assert "Only staff" in said.call_args.args[0]
        i = await click(1, "revert")
        ask = i.response.send_message.call_args.kwargs["view"]
        assert e.match(mid)["phase"] == "done"
        await ask.children[0].callback(i)
        assert e.match(mid)["phase"] == "cancelled"
        await drain(bot)
        shown = result()
        assert shown["attachments"] == [] and [b.label for b in shown["view"].children] == ["Restore result"]
        i = await click(1, "restore")
        await i.response.send_message.call_args.kwargs["view"].children[0].callback(i)
        await drain(bot)
        assert e.match(mid)["phase"] == "done" and result()["attachments"][0].filename.endswith(".png")
        i = interaction(world, 1)
        await command(bot, "reportcard").callback(i, mid)
        assert i.followup.send.call_args.kwargs["file"].filename == f"report-card-{mid}.png"
    asyncio.run(go())


def test_match_channel_reminds_players_before_it_closes(world, monkeypatch):  # noqa: F811
    monkeypatch.setattr(replay, "parser", lambda: "rrrocket")  # as if it were installed

    async def go():
        for on in (True, False):
            e, bot, q = ready(world, 2, best_of=3)
            results = world.add(discord.TextChannel, "results")
            e.update_queue(q, "1", config={"results_channel_id": results.id, "temp_channels": True, "replays": on})
            mid = play_here(e, q, None)
            await drain(bot)
            text = world.channels[int(json.loads(e.match(mid)["discord"])["text"])]
            e.set_result(mid, 0, "1")
            await drain(bot)
            closing = next(x for x in text.log if x and "closes in 30 seconds" in x)
            assert ("Add replays" in closing and f"<#{results.id}>" in closing) == on
            (result,) = results.messages.values()
            assert any("report card" in f.name for f in result["embed"].fields) == on
    asyncio.run(go())


def test_card_is_posted_when_replays_come_after_the_result(world, monkeypatch):  # noqa: F811
    async def go():
        e, bot, q = ready(world, 2, best_of=3)
        results = world.add(discord.TextChannel, "results")
        e.update_queue(q, "1", config={"results_channel_id": results.id})
        mid = play_here(e, q, None)
        await drain(bot)
        teams = {p["name"]: p["team"] for p in e.match_view(e.match(mid))["players"]}
        started = int(e.match(mid)["created_at"]) + 5
        monkeypatch.setattr(replay, "parser", lambda: "x")
        monkeypatch.setattr(replay, "parse", lambda data: props(teams, (3, 0), data.decode(), started + int(data[1:])))
        file = lambda name: SimpleNamespace(filename=f"{name}.replay", size=9, read=AsyncMock(return_value=name.encode()))
        e.set_result(mid, 0, "1")
        await drain(bot)
        (result,) = results.messages.values()
        assert "file" not in result
        assert result["embed"].fields[-1].name == "🎞️ Want a report card?"
        said = await bot.add_replays(mid, world.members[2], [file("G1")])
        assert "results channel" in said["content"]
        await drain(bot)
        assert len(results.messages) == 2 and "attachments" not in result
        assert not any("report card" in f.name for f in result["embed"].fields)  # nothing left to remind anyone about
        card = list(results.messages.values())[1]
        assert card["file"].filename == f"report-card-{mid}.png" and f"match #{mid}" in card["content"]
        await bot.add_replays(mid, world.members[2], [file("G2")])
        await drain(bot)
        assert len(results.messages) == 2 and card["attachments"][0].filename.endswith(".png")  # updated, not posted twice
        e.revert(mid, "1")
        await drain(bot)
        assert list(results.messages.values()) == [result]
        e.restore(mid, "1")
        await drain(bot)
        assert len(results.messages) == 2
    asyncio.run(go())


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
@pytest.mark.parametrize("voted", [True, False])
def test_a_series_counts_whole_in_any_order(e, voted, order):
    mid = live(e, quiet(e, best_of=3))
    if voted:
        e.set_result(mid, 1, "9")
    games = [dict(score=(5, 6), guid="G1", at=NOW + 60), dict(score=(3, 2), guid="G2", at=NOW + 600),
             dict(score=(2, 5), guid="G3", at=NOW + 1000)]
    for i in order:
        assert add(e, mid, **games[i]) == "counted"
    m = e.match_view(e.match(mid))
    assert m["phase"] == "done" and m["winner"] == 1 and m["score"] == [1, 2]
    assert [g["score"] for g in m["games"]] == [[5, 6], [3, 2], [2, 5]] and not m["replays"]


def test_games_after_the_series_do_not_count(e):
    mid = live(e, quiet(e, best_of=3))
    e.set_result(mid, 1, "9")
    add(e, mid, score=(0, 1), guid="G1", at=NOW + 60)
    add(e, mid, score=(0, 1), guid="G2", at=NOW + 600)
    with pytest.raises(QueueError, match="already won"):
        add(e, mid, score=(1, 0), guid="G3", at=NOW + 1000)
    with pytest.raises(QueueError, match="already in"):
        add(e, mid, score=(0, 1), guid="G4", at=NOW + 300)
    assert e.match_view(e.match(mid))["score"] == [0, 2]
