"""The My Stats and alert buttons, the weekly recap, and the numbers behind them."""
import re
import asyncio
import io
import json
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import discord
import pytest
from PIL import Image

from inhouse import card, extras
from inhouse.engine import Engine, QueueError
from inhouse.insights import climb, climb_text
from inhouse.rating import SIGMA_MIN, update, win_chance
from test_bot import drain, make_bot, world  # noqa: F401
from test_engine import Clock, queue

RANKS = [{"name": n, "color": "#ffffff", "min_mmr": a, "min_duel": a - 400} for n, a in (("D", 0), ("C", 900), ("B", 970), ("A", 1025))]


@pytest.fixture
def e():
    eng = Engine(clock=Clock())
    eng.clock.now = 1_798_000_000.0
    for i in range(1, 9):
        eng.upsert_user(i, f"P{i}")
    return eng


def play(e, q, blue, orange, winner=0):
    for u in (*blue, *orange):
        e.join(q, u)
    mid = e.active_match_of(blue[0])["id"]
    for u in (*blue, *orange):
        e.ready(mid, u)
    e._run("UPDATE matches SET phase='live' WHERE id=?", mid)
    for t, team in enumerate((blue, orange)):
        for u in team:
            e._run("UPDATE match_players SET team=? WHERE match_id=? AND user_id=?", t, mid, str(u))
    e.clock.now += 600
    e.set_result(mid, winner, "1")
    return mid


def test_climb():
    at = lambda mmr, duel=False: climb(RANKS, mmr, duel)
    assert (at(970)["next"], at(970)["left"], at(970)["level"]) == ("A", 55, 2)
    assert at(970)["at"] == pytest.approx(2 / 3, abs=.001) and at(935)["at"] == pytest.approx(.5, abs=.001)
    assert at(100)["at"] == 0 and at(850)["at"] == pytest.approx(1 / 6, abs=.001) and at(850)["left"] == 50
    assert at(1100)["next"] is None and at(1100)["at"] == 1 and "75 MMR above where A" in climb_text(at(1100))
    assert at(570, True)["level"] == 2 and climb(RANKS[:1], 5, False) is None and climb_text(at(1024.4)) == "1 MMR to A, about 1 win"
    assert at(970)["wins"] == 7 and climb(RANKS, 970, False, 20)["wins"] == 3  # 55 MMR to go


def test_win_chance_is_what_mmr_uses():
    even = [[(1000, SIGMA_MIN)] * 2] * 2
    assert win_chance(even) == .5
    uneven = [[(1100, 3)] * 2, [(1000, 3)] * 2]
    assert .5 < win_chance(uneven) < 1 and win_chance(uneven[::-1]) == pytest.approx(1 - win_chance(uneven))
    up, down = (update(t, (1, 0))[0][0][0] - t[0][0][0] for t in (uneven, uneven[::-1]))
    assert up < down  # the favorite gains less


def test_recap(e):
    q = queue(e, streaks=False)
    assert e.recap(0, e.clock() + 1) is None
    start = e.clock()
    for _ in range(3):
        play(e, q, (1, 2), (3, 4))
    last = play(e, q, (1, 2), (3, 4), 1)
    play(e, q, (5, 6), (7, 8))
    r = e.recap(start, e.clock() + 1)
    assert (r["matches"], r["players"], r["played"]) == (5, 8, (4, ["1", "2", "3", "4"][:3]))
    assert r["streak"] == (3, [(q, "1"), (q, "2")]) and r["gained"][1] == [(q, "1"), (q, "2")]
    assert (r["upset"]["match"], r["upset"]["players"]) == (last, ["3", "4"]) and r["upset"]["chance"] < .5
    assert r["duo"] == {"players": ("1", "2"), "wins": 3, "games": 4}
    assert e.recap(start - 900, start) is None


def test_test_players_are_left_out(e):
    q = queue(e, team_size=1)
    e.upsert_user("1001", "robot")
    play(e, q, (1,), ("1001",))
    assert e.recap(0, e.clock() + 1) is None and not e.fills()["fills"] and not e.fairness()["matches"]


def test_fairness_and_fill_times(e):
    q = queue(e, team_size=1, streaks=False)
    e.join(q, 1)
    e.clock.now += 300
    e.join(q, 2)
    mid = e.active_match_of(1)["id"]
    e.set_result(mid, None, "1")
    filled = e.match(mid)["created_at"]
    for _ in range(4):
        play(e, q, (1,), (2,))
    f = e.fairness()
    assert f["matches"] == 3  # the first was dead even, so nobody was favored
    assert f["won"] == 100 and 50 < f["expected"] < 100 and f["off"] == 0 and sum(g["matches"] for g in f["groups"]) == 3
    assert f["reasons"] == [("Cancelled by staff", 1)] and f["waits"] == [{"queue": "Test", "matches": 1, "typical": 300}]
    assert [q, filled] in e.fills()["fills"] and len(e.fills()["fills"]) == 5


def test_how_long_a_queue_took_survives_the_match(e):
    q = queue(e, team_size=1)
    e.join(q, 1)
    e.clock.now += 90
    e.join(q, 2)
    mid = e.active_match_of(1)["id"]
    e.ready(mid, 1), e.ready(mid, 2)
    e.set_result(mid, 0, "1")
    assert json.loads(e.match(mid)["data"])["waited"] == 90


def test_recap_time():
    at = lambda *when: datetime(*when, tzinfo=extras.EASTERN).timestamp()
    assert extras.next_recap(at(2026, 12, 27, 2)) == at(2026, 12, 27, 18)
    assert extras.next_recap(at(2026, 12, 27, 18)) == at(2027, 1, 3, 18) == extras.next_recap(at(2026, 12, 28, 9))


def click(uid, custom_id):
    i = SimpleNamespace(type=discord.InteractionType.component, data={"custom_id": custom_id}, response=AsyncMock(), followup=AsyncMock())
    i.user = SimpleNamespace(id=uid, name=f"P{uid}", global_name=None, display_name=f"P{uid}", nick=None,
                             display_avatar=SimpleNamespace(with_size=lambda _: SimpleNamespace(url="")))
    return i


def test_my_stats(world):
    async def go():
        e, bot = make_bot(world, 2)
        q = e.create_queue("1s", {"team_size": 1, "placements": 1}, "1", world.home.id)
        i = click(1, f"iq:mine:{q}")
        await bot.pressed(i)
        assert "haven't finished a match" in i.followup.send.await_args.args[0]
        e.join(q, 1), e.join(q, 2)
        mid = e.active_match_of(1)["id"]
        e.ready(mid, 1), e.ready(mid, 2)
        e.set_result(mid, 0, "1")
        i = click(1, f"iq:mine:{q}")
        await bot.pressed(i)
        i.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        sent = i.followup.send.await_args
        assert "MMR" in sent.args[0] and sent.kwargs["ephemeral"] and sent.kwargs["file"].filename == "my-stats.png"
        assert Image.open(sent.kwargs["file"].fp).size == (1000, 616)
    asyncio.run(go())


def test_alert_goes_out_once(world):
    async def go():
        e, bot = make_bot(world, 6)
        q = e.create_queue("4Mans", {"team_size": 2}, "1", world.home.id)
        assert "Alert on" in bot.alert(q, 5) and "Alert off" in bot.alert(q, 5) and "2 or fewer" in bot.alert(q, 5)
        bot.alert(q, 2), bot.alert(q, 6)
        e.join(q, 1)
        await drain(bot)
        world.members[5].send.assert_not_awaited()
        e.join(q, 2)
        await drain(bot)
        await asyncio.sleep(0.02)
        world.members[5].send.assert_awaited_once()
        assert "2 of 4 spots are taken, so it needs **2 more players**" in world.members[5].send.await_args.args[0] and f"<#{world.home.id}>" in world.members[5].send.await_args.args[0]
        world.members[2].send.assert_not_awaited()  # joined by themselves
        e.join(q, 3)
        await drain(bot)
        await asyncio.sleep(0.02)
        world.members[5].send.assert_awaited_once()
        assert not e.get_meta("alerts").get(str(q))
        for uid, said in ((5, "almost full right now"), (1, "already in this queue")):
            with pytest.raises(QueueError, match=said):
                bot.alert(q, uid)
        e.clear_queue(q, "1")
        bot.alert(q, 5)
        real = e.clock
        e.clock = lambda: real() + extras.ALERT_LASTS + 1
        assert not bot._alerts()
    asyncio.run(go())


def test_still_want_to_queue(world):
    async def go():
        e, bot = make_bot(world, 3)
        real, late = e.clock, [0]
        e.clock = lambda: real() + late[0]
        q = e.create_queue("6Mans", {"team_size": 3}, "1", world.home.id)
        for uid in (1, 2, 3):
            e.join(q, uid)
        world.members[3].send.side_effect = discord.Forbidden(SimpleNamespace(status=403, reason="no"), "DMs off")
        await drain(bot)
        panel = lambda: next(iter(world.home.messages.values()))
        ids = lambda view: [c.custom_id for c in view.children if getattr(c, "custom_id", None)]
        assert "I'll ask who still wants to queue" in panel()["embed"].description and f"iq:stay:{q}" not in ids(panel()["view"])
        late[0] = 3601
        e.tick()
        await drain(bot)
        sent = world.members[1].send.await_args
        assert "Still want to play 6Mans?" in sent.args[0] and "(3/6)" in sent.args[0]
        yes, no = ids(sent.kwargs["view"])
        assert "**P1**" not in panel()["embed"].description.split("Waiting for:")[1] and "P1, P2, P3" in panel()["embed"].description
        assert f"iq:stay:{q}" in ids(panel()["view"])

        async def dm(uid, custom_id):
            i = click(uid, custom_id)
            i.guild_id = None
            await bot.client.on_interaction(i)
            return i.response.edit_message.await_args.kwargs
        bot.client.servers = {bot.guild_id: bot}
        said = await dm(1, yes)
        assert "still in the **6Mans** queue" in said["content"] and said["view"] is None
        assert "You left" in (await dm(2, no))["content"]
        i = click(3, f"iq:stay:{q}")  # no DMs, so from the queue message
        i.guild_id = bot.guild_id
        await bot.pressed(i)
        assert "still in" in i.response.send_message.await_args.args[0]
        assert [x["user_id"] for x in e.entries(q)] == ["1", "3"] and not e.still_check(q)
        await drain(bot)
        assert f"iq:stay:{q}" not in ids(panel()["view"])
        assert "not in this queue any more" in (await dm(2, yes))["content"]
        assert world.members[1].send.await_count == 1
    asyncio.run(go())


def test_run_it_back(world):
    async def go():
        e, bot = make_bot(world, 2)
        q = e.create_queue("1s", {"team_size": 1}, "1", world.home.id)
        e.join(q, 1), e.join(q, 2)
        mid = e.active_match_of(1)["id"]
        e.ready(mid, 1), e.ready(mid, 2)
        e.set_result(mid, 0, "1")
        await drain(bot)
        shown = [c.custom_id for m in world.home.messages.values() if m.get("view") for c in m["view"].children if getattr(c, "custom_id", None)]
        assert f"iq:again:{mid}" in shown and f"iq:mine:{q}" in shown and f"iq:alert:{q}" in shown
        i = click(1, f"iq:again:{mid}")
        await bot.pressed(i)
        assert "You're in" in i.response.send_message.await_args.args[0] and [x["user_id"] for x in e.entries(q)] == ["1"]
    asyncio.run(go())


def test_recap_posts_once(world):
    async def go():
        e, bot = make_bot(world, 2)
        q = e.create_queue("1s", {"team_size": 1, "best_of": 1}, "1", world.home.id)
        chat = world.add(discord.TextChannel, "yap")
        now = [extras.next_recap(1_798_000_000) - 3600]
        e.clock = lambda: now[0]
        e.set_meta("recap", {"channel": chat.id})
        for _ in range(3):
            e.join(q, 1), e.join(q, 2)
            mid = e.active_match_of(1)["id"]
            e.ready(mid, 1), e.ready(mid, 2)
            e.set_result(mid, next(p["team"] for p in e.players(mid) if p["user_id"] == "1"), "1")

        async def tick(by):
            now[0] += by
            bot.recap_tick()
            await asyncio.sleep(0.02)
        await tick(61)
        assert e.get_meta("recap")["next"] == extras.next_recap(now[0]) and not chat.messages
        await tick(3600)
        await tick(61)
        assert len(chat.messages) == 1
        text = "\n".join(f"{f.name} {f.value}" for f in next(iter(chat.messages.values()))["embed"].fields)
        assert re.search(r"Most MMR gained \*\*\+\d+\*\* · P1\n", text) and "<@" not in text and "**3 in a row** · P1" in text and "Biggest upset" not in text and "Best duo" not in text
        await tick(8 * 86400)  # nobody played, and the bot was off when it was due
        assert len(chat.messages) == 1 and e.get_meta("recap")["next"] > now[0]
    asyncio.run(go())


def test_picture_fits_any_name():
    p = {"name": "An extremely long player name that goes on", "queue": "6Mans", "mmr": 1012, "position": 5, "players": 34, "wins": 104, "losses": 100,
         "ties": 0, "win_rate": 51, "peak": 1100, "streak": -12, "rank": None, "climb": None, "day": {"change": 0, "points": []}, "last": []}
    assert Image.open(card.draw_stats(p)).size == (1000, 470)
    assert Image.open(card.draw_stats({**p, "climb": climb(RANKS, 1012, False), "rank": {"icon": "b"}})).size == (1000, 616)
    assert isinstance(card.draw_stats(p), io.BytesIO)
