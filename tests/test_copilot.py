"""The copilot-log and 6mans-log channels, the daily upload limit, and the app's question about queues."""
import asyncio
from types import SimpleNamespace

import discord
import pytest

from inhouse import copilot, replay, web
from inhouse.copilot import CopilotLog
from inhouse.engine import Engine, QueueError
from inhouse.lab import DAY, MOST_A_DAY
from test_bot import Guild, response
from test_lab import ROLE, client, run, signed_in, world  # noqa: F401


copilot.MAYOR = 42  # somebody to ping


def made(link="https://x.com"):
    engine, guild = Engine(":memory:"), Guild()
    server = SimpleNamespace(engine=engine, guild=guild, link=lambda path="": link and f"{link}{path}")
    clock = SimpleNamespace(now=10000)
    return CopilotLog(server, lambda: clock.now), guild, clock


def test_uploads_are_listed_and_only_failures_ping_mayor():
    log, guild, clock = made()
    log.added("Ann", "a game")
    assert asyncio.run(log.flush()) == 0                                  # no such channel yet
    channel = guild.add(discord.TextChannel, "🧪-copilot-log")
    assert asyncio.run(log.flush()) == 0                                  # and nothing old is posted later
    log.added("*Ann*", "a game to match #5", "/match/5"); log.added_hidden(); log.added_hidden()
    asyncio.run(log.flush())
    (sent,) = channel.messages.values()
    assert "(https://x.com/match/5)" in sent["embed"].description and "2 private or unlisted games were added" in sent["embed"].description
    assert sent["content"] is None and "**\\\\*Ann" in sent["embed"].description.replace("\\", "\\\\") and sent["allowed_mentions"].users is False
    channel.messages.clear()
    log.failed("It broke @everyone"); asyncio.run(log.flush())
    (sent,) = channel.messages.values()
    assert sent["content"] == f"<@{copilot.MAYOR}>" and [u.id for u in sent["allowed_mentions"].users] == [copilot.MAYOR] and sent["allowed_mentions"].everyone is False
    channel.messages.clear()
    log.failed("Again"); asyncio.run(log.flush())
    assert [m["content"] for m in channel.messages.values()] == [None]    # one ping for a run of failures
    clock.now += 601
    log.failed("Later"); asyncio.run(log.flush())
    assert [m["content"] for m in channel.messages.values()] == [None, f"<@{copilot.MAYOR}>"]


def test_fast_uploads_are_one_post_every_ten_minutes():
    log, guild, clock = made()
    channel = guild.add(discord.TextChannel, "copilot-log")
    def titles():
        asyncio.run(log.flush())
        found = [m["embed"].title for m in channel.messages.values()]
        channel.messages.clear()
        return found
    for _ in range(5):                                                     # a few: each is posted as it comes
        log.added("Ann", "a game"); clock.now += 30
        assert titles() == ["New replay"]
    for n in range(19):                                                    # now they're fast: nothing for ten minutes
        log.added("Ann", "a game") if n % 2 else log.added_hidden(); clock.now += 30
        assert titles() == []
    log.failed("Broken")
    assert titles() == ["A replay failed"]                                 # a failure doesn't wait for the others
    clock.now += 30
    assert titles() == ["19 new replays"]
    log.added("Ann", "a game")
    assert titles() == []
    assert asyncio.run(log.flush(all=True)) == 1                           # a restart posts what is waiting
    channel.messages.clear(); clock.now += 700
    log.added("Ann", "a game")
    assert titles() == ["New replay"]                                      # calm again: straight away
    for _ in range(30):
        log.failed("Broken")
    assert titles() == ["30 replays failed"]
    log.failed("Broken"); clock.now += 30
    assert titles() == []


def test_a_big_batch_fits_in_a_message():
    log, guild, _ = made()
    channel = guild.add(discord.TextChannel, "copilot-log")
    for n in range(200):
        log.added(f"Player {n}", "a game to 6Mans #123, Blue 3 - 1 Orange", "/match/123")
    asyncio.run(log.flush())
    (sent,) = channel.messages.values()
    assert len(sent["embed"].description) < 4096 and "more" in sent["embed"].description[-20:]


def test_each_release_is_posted_once_in_its_own_channel():
    log, guild, _ = made()
    texts = {"copilotlog": "# x\n\n## Two\n\n- b [d](/docs/faq)\n\n## One\n\n- a\n", "6manslog": "# x\n\n## Site\n\n- s\n"}
    assert asyncio.run(log.post_news(texts)) == 0
    lab, site = guild.add(discord.TextChannel, "copilot-log"), guild.add(discord.TextChannel, "📣6mans-log")
    lab.send.side_effect, good = discord.HTTPException(response(500), "down"), lab.send.side_effect
    assert asyncio.run(log.post_news(texts)) == 1                          # the other channel still gets its own
    lab.send.side_effect = good
    assert asyncio.run(log.post_news(texts)) == 2 and asyncio.run(log.post_news(texts)) == 0
    assert [m["embed"].title for m in lab.messages.values()] == ["One", "Two"] and [m["embed"].title for m in site.messages.values()] == ["Site"]
    assert "(https://x.com/docs/faq)" in list(lab.messages.values())[1]["embed"].description
    local, guild, _ = made(link=None)
    guild.add(discord.TextChannel, "copilot-log")
    assert asyncio.run(local.post_news(texts)) == 0                        # never from someone's own computer


def test_what_is_written_fits_in_discord():
    for file in copilot.NEWS.values():
        found = copilot.releases(file.read_text(encoding="utf-8"))
        assert found and all(len(h) <= 256 and len(b) < 3900 for h, b in found)


@pytest.fixture
def sending(world, monkeypatch):  # noqa: F811
    e, lab, bridge, app, mid = world
    e.set_meta("lab_role", ROLE)
    got = {"at": 0, "fits": 0, "winner": 0, "score": [3, 1], "sure": True, "stats": {}, "picture": "replay:A", "replay": True, "rows": [{"name": "Me"}, {"name": "You"}]}
    monkeypatch.setattr(replay, "parse", lambda data: {})
    monkeypatch.setattr(replay, "interpret", lambda props, who: got)
    monkeypatch.setattr(e, "awaiting_replays", lambda uid: [])
    monkeypatch.setattr(lab, "own_full", lambda *_: False)
    lab.news = CopilotLog(SimpleNamespace(link=lambda p="": f"https://x.com{p}", guild=None))
    return e, lab, app, got


def test_the_log_keeps_hidden_games_hidden(sending, monkeypatch):
    e, lab, app, got = sending
    async def go():
        c = await signed_in(app, "2")
        send = lambda share: c.post(f"/api/lab/replay?me=Me&share={share}", content=b"x")
        for n, share in enumerate(("me", "unlisted", "public", "public")):
            got["picture"] = f"replay:{min(n, 2)}"
            r = await send(share)
            assert r.status_code == 200 and "guid" not in r.json()
        assert lab.news.hidden == 2 and len(lab.news.good) == 1 and "#/replay/2" in lab.news.good[0]    # and the repeat isn't news
        def broken(data): raise QueueError(replay.BROKEN)
        monkeypatch.setattr(replay, "parse", broken)
        assert (await send("unlisted")).status_code == 409 and (await send("public")).status_code == 409
        assert lab.news.bad[0].startswith("I couldn't read") and lab.news.bad[1].startswith("**")
    run(go())


def test_a_post_links_to_both_places(sending):
    e, lab, app, got = sending
    key, guid, ball = lab.app_key("9", "2"), "AB" * 16, "0123abcd-1111-2222-3333-444455556666"
    async def go():
        c, h = client(app), {"Authorization": f"Bearer {key}", "X-Portal": "1", "X-Me": "Me"}
        tell = lambda m, i=ball, h=h: c.post("/api/lab/app/ball", json={"match": m, "id": i}, headers=h)
        for share, n in (("public", guid), ("me", "CD" * 16)):
            lab.app_share("9", "2", share)
            got["picture"] = f"replay:{n}"
            r = await c.post("/api/lab/app/replay", content=b"x", headers=h)
            assert r.status_code == 200 and r.json()["page"] == f"/lab#/replay/{n}" and "guid" not in r.json()
            assert (await tell(n)).status_code == 200
        (line,) = lab.news.good                                                            # the private one stays a number
        assert f"[6mans.com](https://x.com/lab#/replay/{guid}), [ballchasing](https://ballchasing.com/replay/{ball})" in line and lab.news.hidden == 1
        assert (await tell(guid)).status_code == 200 and lab.news.good == [line]           # only once
        assert (await tell(guid, "x) [evil](https://evil.example")).status_code == 422
        assert (await tell(guid, h={"X-Portal": "1"})).status_code in (401, 403)
    run(go())


def test_a_hundred_a_day_from_the_site_and_the_app_together(sending):
    e, lab, app, got = sending
    now = [lab.clock()]
    lab.clock = lambda: now[0]
    key = lab.app_key("9", "2")
    async def go():
        c = await signed_in(app, "2")
        site = lambda: c.post("/api/lab/replay?me=Me", content=b"x")
        phone = lambda: c.post("/api/lab/app/replay", content=b"x", headers={"Authorization": f"Bearer {key}", "X-Portal": "1", "X-Me": "Me"})
        for n in range(MOST_A_DAY - 2):
            lab.sent("9", "2")
        got["picture"] = "replay:one"
        assert (await site()).status_code == 200 and (await site()).json()["again"]       # one they already have doesn't count
        got["picture"] = "replay:two"
        assert (await phone()).status_code == 200
        for r in (await site(), await phone()):
            assert r.status_code == 429 and r.headers["X-Limit"] == "1" and "100 replays in 24 hours" in r.json()["error"]
        assert not lab.news.bad and not lab.wait_for("9", "1")                            # nobody is pinged, and others aren't held up
        now[0] += DAY + 1
        got["picture"] = "replay:three"
        assert (await site()).status_code == 200
    run(go())


def test_the_app_hears_about_queues(world, monkeypatch):  # noqa: F811
    e, lab, bridge, app, mid = world
    e.set_meta("lab_role", ROLE)
    monkeypatch.setattr(web, "LISTEN", 5)
    head = {"Authorization": f"Bearer {lab.app_key('9', '2')}", "X-Portal": "1"}
    async def go():
        async with client(app) as c:
            assert (await c.get("/api/lab/app/waiting")).status_code == 401
            one = (await c.get("/api/lab/app/waiting", headers=head)).json()
            assert one["queues"] and "tag" in one
            later = asyncio.create_task(c.get(f"/api/lab/app/waiting?seen={one['tag']}", headers=head))
            await asyncio.sleep(.3)
            assert not later.done()                                                       # quiet while nothing changes
            e.upsert_user("77", "New")
            e.join(one["queues"][0]["id"], "77")
            two = (await asyncio.wait_for(later, 2)).json()
            assert two["queues"][0]["n"] == one["queues"][0]["n"] + 1 and two["tag"] != one["tag"]
            bridge.held = {}
            assert (await c.get("/api/lab/app/waiting", headers=head)).status_code == 403
    run(go())


def test_visits_are_logged_once(world, caplog):  # noqa: F811
    e, lab, bridge, app, mid = world
    async def go():
        c = await signed_in(app, "2")
        caplog.clear()
        with caplog.at_level("INFO", "inhouse.visits"):
            await c.get("/api/state")
            await c.get("/api/state")
            await client(app).get("/api/state")
        return [r.getMessage() for r in caplog.records if r.name == "inhouse.visits"]
    said = run(go())
    assert len(said) <= 1 and all("(2) opened the site" in x for x in said)


def test_connecting_the_app_is_only_done_once_the_app_has_it(world):  # noqa: F811
    e, lab, bridge, app, mid = world
    now = [lab.clock()]
    lab.clock = lambda: now[0]
    assert lab.app_linked("9", "2") == 0
    key = lab.app_key("9", "2")
    assert lab.app_linked("9", "2") == 1
    lab.app_step(key, 2); lab.app_step(key, 2)
    assert lab.app_linked("9", "2") == 2          # opened, and may still be asking the player
    now[0] += 300
    lab.app_step(key, 2)
    assert lab.app_linked("9", "2") == 3          # it came back, so it kept the key
    key = lab.app_key("9", "2")
    assert lab.app_linked("9", "2") == 1          # a new key starts over
    lab.app_step(key, 3)
    assert lab.app_linked("9", "2") == 3


def test_every_picture_in_the_docs_opens(world):  # noqa: F811
    import re
    from io import BytesIO
    from PIL import Image
    app = world[3]
    async def go():
        async with client(app) as c:
            found = 0
            for _, names in web.DOCS:
                for name in names:
                    for path, w, h in re.findall(r"!\[[^\]]*\]\((\S+) (\d+)x(\d+)\)", (await c.get(f"/api/pages/{name}")).json()["text"]):
                        r = await c.get(path)
                        assert r.status_code == 200 and Image.open(BytesIO(r.content)).size == (int(w), int(h)), path
                        found += 1
            assert found >= 9 and (await c.get("/static/guide/nope.webp")).status_code == 404
    run(go())


def test_ranked_leaderboard_only_has_public_ranked_games(world):  # noqa: F811
    import json
    from inhouse.lab import Lab
    e, lab, bridge, app, mid = world
    def add(uid, guid, playlist, how):
        line = {"id": guid, "epoch": 5, "size": 2, "duration": 300, "playlist": playlist, "winner": 1, "team": 1, "players": [], "me": {"time": 290, "score": 400, "goals": 2, "shots": 3}}
        lab._save_own("9", uid, guid, {"epoch": 5, "summary": "{}", "rows": {uid: json.dumps(line)}}, b"x")
        lab.share("9", uid, guid, how)
    add("2", "A", "Ranked Doubles", "public"); add("2", "B", "Ranked Doubles", "unlisted"); add("2", "C", "Ranked Doubles", "me")
    add("3", "D", "Casual Doubles", "public"); add("3", "E", "Private", "public"); add("3", "F", "Ranked Duel", "public")
    board = lambda where: json.loads(where.ranked("9", e)())
    d = board(lab)
    assert sorted((g["g"], g["l"], g["p"][0][0], g["p"][0][1]) for g in d["games"]) == [("A", "Doubles", "2", 1), ("F", "Duel", "3", 1)] and set(d["people"]) == {"2", "3"}
    assert all(len(g["p"][0]) == 3 + len(d["keys"]) for g in d["games"])
    lab.share("9", "2", "A", "me"); lab.drop_own("9", "3", "F")
    assert board(lab)["games"] == []
    lab.share("9", "2", "A", "public"); lab.db.execute("DELETE FROM ranked")   # a server from before the leaderboard
    again = Lab(lab.folder if hasattr(lab, "folder") else lab.waiting.parent)
    assert [g["g"] for g in board(again)["games"]] == ["A"]
    again.db.close()


def test_nobody_is_pinged_when_nobody_is_set(monkeypatch):
    monkeypatch.setattr(copilot, "MAYOR", 0)
    log, guild, clock = made()
    channel = guild.add(discord.TextChannel, "copilot-log")
    log.failed("It broke"); asyncio.run(log.flush())
    (sent,) = channel.messages.values()
    assert sent["content"] is None and sent["allowed_mentions"].users is False
