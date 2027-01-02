"""Replay Copilot: who gets in, and what happens to a replay on the way."""
import asyncio
import gzip
import json
import struct
import os
import time
from pathlib import Path

import pytest

from inhouse import assets, replay, web
from inhouse.engine import Engine
from inhouse.lab import WAIT, Lab, worker_path
from inhouse.web import create_app
from tests.test_corrections import quiet
from tests.test_engine import live
from tests.test_web import Bridge, FakeDemo, client, run, settings, signed_in

ROLE = "77"
PATHS = ["status", "library", "board", "ranked", "groups", "group/1", "match/1", "replay/A1", "replay/A1/frames", "coach-app", "typed", "open", "made", "app"]


class Roles(Bridge):
    home, held = True, {"2": [ROLE], "3": ["78"]}

    async def member(self, uid):
        m = await super().member(uid)
        return m and {**m, "roles": self.held.get(uid, [])}

    def about(self):
        return {"id": "9", "name": "Test", "home": self.home, "icon": "", "members": 3}

    def roles(self):
        return [{"id": ROLE, "name": "Lab"}, {"id": "78", "name": "Other"}]


def put(lab, server="9", mid=1, guid="A1", users=("1", "2")):
    line = lambda u: json.dumps({"id": guid, "who": u})
    lab._save(server, mid, guid, {"epoch": 5, "summary": json.dumps({"id": guid}), "slim": json.dumps({"id": guid}), "board": json.dumps({"g": guid, "m": mid, "e": 5, "n": 1, "d": 300, "p": [[u, 1, 300] for u in users], "f": {}}),
                                  "rows": {u: line(u) for u in users}}, gzip.compress(b"frames"))


def count(e, mid, guid="A1"):
    m = e.match(mid)
    e._set(mid, data={**json.loads(m["data"]), "games": [{"winner": 0, "score": [1, 0], "stats": {}, "picture": f"replay:{guid}", "at": 5}]})


@pytest.fixture
def world(tmp_path):
    e = Engine()
    for uid, name in Bridge.people.items():
        e.upsert_user(uid, name)
    for i in range(4, 14):
        e.upsert_user(i, f"P{i}")
    mid = live(e, quiet(e))
    count(e, mid)
    lab, bridge = Lab(tmp_path), Roles()
    put(lab, mid=mid)
    for uid in "123":
        lab.join("9", uid)
    app = create_app(e, bridge, settings(), FakeDemo(), type("S", (), {"servers": {}, "find": lambda *_: None})(), None, lab)
    yield e, lab, bridge, app, mid
    lab.db.close()


def answers(app, uid, mid):
    async def go():
        c = await signed_in(app, uid) if uid else client(app)
        return [(await c.get(f"/api/lab/{p.replace('group/1', f'group/{mid}')}")).status_code for p in PATHS]
    return run(go())


@pytest.fixture(autouse=True)
def full_speed(monkeypatch):
    """Linux counts processor time and Windows doesn't, so the tests don't either. The ones about Burst bring their own numbers."""
    monkeypatch.setattr("inhouse.lab.Burst._used", staticmethod(lambda: None))


@pytest.fixture(autouse=True)
def app_download_on(monkeypatch, tmp_path):
    """Who may download the app is checked whether or not the download is paused right now."""
    monkeypatch.setattr("inhouse.web.APP_PAUSED", False)
    if not web.APP_FILE.exists():  # a fresh copy of the code has no app in it
        (tmp_path / "app.exe").write_bytes(b"app")
        monkeypatch.setattr("inhouse.web.APP_FILE", tmp_path / "app.exe")


def test_safety_note_is_about_the_app_people_get():
    """The note on the Live match page quotes checks of one exact file."""
    import hashlib
    lab = Path(web.__file__).parent
    if not (lab / "lab" / "6mans-coach.exe").exists():
        pytest.skip("the app is published in its own repository")
    mark = hashlib.sha256((lab / "lab" / "6mans-coach.exe").read_bytes()).hexdigest()
    assert mark in (lab / "static" / "lab" / "getcoach.js").read_text(encoding="utf-8")


def test_paused_download_gives_no_file(world, monkeypatch):
    e, lab, bridge, app, mid = world
    monkeypatch.setattr("inhouse.web.APP_PAUSED", True)
    async def go():
        c = await signed_in(app, "1")
        return await c.get("/api/lab/coach-app"), await c.get("/api/lab/library"), await client(app).get("/api/lab/coach-app")
    paused, library, out = run(go())
    assert paused.status_code == 409 and "coming soon" in paused.json()["error"] and library.status_code == 200 and out.status_code == 401


def test_only_staff_and_the_picked_role_get_in(world):
    e, lab, bridge, app, mid = world
    assert answers(app, None, mid) == [401] * len(PATHS)          # signed out
    assert answers(app, "1", mid) == [200] * len(PATHS)           # staff
    assert answers(app, "2", mid) == [403] * len(PATHS)           # no role picked yet, so staff only
    e.set_meta("lab_role", ROLE)
    assert answers(app, "2", mid) == [200] * len(PATHS)
    assert answers(app, "3", mid) == [403] * len(PATHS)           # has a different role
    bridge.held = {}
    assert answers(app, "2", mid) == [403] * len(PATHS)           # the role was taken away
    bridge.people = {k: v for k, v in Bridge.people.items() if k != "1"}
    assert set(answers_after(app, mid)) == {401}         # signed in, but no longer in the Discord server
    bridge.home = False
    assert answers(app, "2", mid) == [404] * len(PATHS)           # other servers don't have it


def answers_after(app, mid):
    async def go():
        c = await signed_in(app, "1")
        return [(await c.get(f"/api/lab/{p}")).status_code for p in PATHS]
    return run(go())


def test_public_view_doesnt_open_it(tmp_path):
    lab = Lab(tmp_path)
    app = create_app(Engine(), Roles(), settings(public_view=True), FakeDemo(), None, None, lab)
    assert answers(app, None, 1) == [401] * len(PATHS)
    lab.db.close()


def test_only_staff_pick_the_role(world):
    e, lab, bridge, app, mid = world

    async def go():
        for uid, name, want in (("2", ROLE, 403), ("1", "999", 409), ("1", ROLE, 200)):
            c = await signed_in(app, uid)
            assert (await c.post("/api/admin/lab", json={"name": name})).status_code == want
        c = await signed_in(app, "1")
        assert (await c.get("/api/admin")).json()["lab"]["role"] == ROLE
        assert (await c.get("/api/state")).json()["me"]["lab"] is True
        assert (await (await signed_in(app, "3")).get("/api/state")).json()["me"]["lab"] is False
        assert (await c.post("/api/admin/lab", json={"name": ""})).status_code == 200
    run(go())
    assert e.get_meta("lab_role") is None
    assert "Replay Copilot" in e.audit_log()[0]["action"]


def test_everyone_sees_their_own_games_and_none_that_were_taken_back(world):
    e, lab, bridge, app, mid = world
    e.set_meta("lab_role", ROLE)

    async def ask(uid, path):
        return (await (await signed_in(app, uid)).get(f"/api/lab/{path}"))
    lib = run(ask("2", "library")).json()
    assert lib["me"] == "discord:2" and [g["who"] for g in lib["games"]] == ["2"]
    assert run(ask("2", f"match/{mid}")).json() == {"games": {"1": "A1"}, "reading": []}
    assert run(ask("2", "groups")).json()[0]["n"] == 1
    board = run(ask("2", "board")).json()
    assert [g["g"] for g in board["games"]] == ["A1"] and set(board["people"]) == {p[0] for p in board["games"][0]["p"]}
    e._set(mid, data={**json.loads(e.match(mid)["data"]), "games": []})   # staff undid it
    assert run(ask("2", "board")).json()["games"] == []
    assert run(ask("2", "library")).json()["games"] == []
    assert run(ask("2", "replay/A1")).status_code == run(ask("2", "replay/A1/frames")).status_code == 404
    assert run(ask("2", f"group/{mid}")).status_code == 404
    lab.sweep({"9": e})
    assert lab.db.execute("SELECT (SELECT COUNT(*) FROM games) + (SELECT COUNT(*) FROM lines)").fetchone()[0] == 0


READING = {"picture": "replay:B2", "rows": [{"name": "a", "id": "1"}, {"name": "b", "id": None}]}
ANSWER = {"epoch": 6, "summary": "{}", "slim": "{}", "board": "{}", "rows": {"1": "{}"}}


def test_a_replay_waits_until_its_game_counts(world, monkeypatch):
    e, lab, bridge, app, mid = world
    jobs = []
    monkeypatch.setattr(lab, "_read", lambda job: jobs.append(job) or (ANSWER, b"f", b"lessons"))
    lab.hold(b"file", READING)
    assert run(lab.step({"9": e})) is False and not jobs and (lab.waiting / "B2.replay").exists()
    count(e, mid, "B2")
    assert run(lab.step({"9": e})) is True
    assert jobs[0]["match"] == mid and jobs[0]["rows"][0]["called"] == "Staffer"
    assert not list(lab.waiting.iterdir())
    assert lab.game("9", e, "B2", "frames") == b"f"


def test_one_that_never_counts_is_deleted_and_a_bad_one_is_given_up_on(world, monkeypatch):
    e, lab, bridge, app, mid = world
    lab.hold(b"file", READING)
    old = time.time() - WAIT - 5
    os.utime(lab.waiting / "B2.json", (old, old))
    run(lab.step({"9": e}))
    assert not list(lab.waiting.iterdir())

    def broken(job):
        raise RuntimeError("stopped with -9")
    monkeypatch.setattr(lab, "_read", broken)
    lab.hold(b"file", READING)
    count(e, mid, "B2")
    for _ in range(4):
        run(lab.step({"9": e}))
    assert not list(lab.waiting.iterdir())


def test_the_oldest_games_make_room(world):
    e, lab, bridge, app, mid = world
    lab.budget = lab.size() + 200_000
    for i in range(6):
        lab._save("9", mid, f"N{i}", {**ANSWER, "epoch": 100 + i}, os.urandom(100_000))
    left = [r[0] for r in lab.db.execute("SELECT guid FROM games ORDER BY epoch")]
    assert "A1" not in left and left[-1] == "N5" and lab.size() <= lab.budget


def test_a_full_disk_doesnt_stop_a_match_from_scoring(monkeypatch):
    def full(*_):
        raise OSError("No space left on device")
    monkeypatch.setattr(replay, "keep", full)
    monkeypatch.setattr(replay, "parse", lambda data: {})
    monkeypatch.setattr(replay, "interpret", lambda props, players: READING)
    assert replay.read(b"x", [], True) == READING


def test_other_servers_replays_arent_kept(monkeypatch):
    kept = []
    monkeypatch.setattr(replay, "keep", lambda *a: kept.append(a))
    monkeypatch.setattr(replay, "parse", lambda data: {})
    monkeypatch.setattr(replay, "interpret", lambda props, players: READING)
    replay.read(b"x", [])
    assert not kept


def test_files_stay_inside_the_folder(world):
    app = world[3]

    async def go():
        c = client(app)
        v = assets.lab_version()
        ok = await c.get(f"/lab-files/{v}/app.js")
        assert ok.status_code == 200 and "immutable" in ok.headers["cache-control"] and "loadLibrary" in ok.text
        if (assets.LAB / "tour-moment.webm").exists():  # the films are too big for the public copy
            film = await c.get(f"/lab-files/{v}/tour-moment.webm", headers={"Range": "bytes=0-99"})
            assert film.status_code == 206 and len(film.content) == 100 and film.headers["content-type"] == "video/webm" and "immutable" in film.headers["cache-control"]
        assert assets.lab_film("../../web.py") is None and assets.lab_film("../ranks/../../web.py") is None
        for bad in ("../../web.py", "..%2F..%2Fweb.py", "lab.html", "nothing.js"):
            r = await c.get(f"/lab-files/{v}/{bad}")
            assert r.status_code == 404 or r.text.startswith("<!doctype html>")  # the site's page, never source
        assert f"/lab-files/{v}/app.js" in (await c.get("/lab")).text
    run(go())


def test_account_ids_never_leave_the_worker():
    import sys
    sys.path.insert(0, str(worker_path().parent))
    worker = pytest.importorskip("worker")
    players = [{"id": "steam:1", "name": "Ann", "platform": "steam"}, {"id": "epic:2", "name": "Bo", "platform": "epic"}]
    who = worker.who_is_who(players, [{"name": "Ann", "id": "5", "called": "Annie"}])
    assert who["steam:1"] == ("discord:5", "Annie") and who["epic:2"][0].startswith("guest:") and "2" != who["epic:2"][0][6:]
    text = worker.renamed('{"steam:1":[1],"p":"epic:2","x":"steam:12"}', {k: v[0] for k, v in who.items()})
    assert json.loads(text)["discord:5"] == [1] and "epic:2" not in text and '"steam:12"' in text


def test_a_game_opened_before_isnt_sent_again_but_access_is_still_checked(world):
    e, lab, bridge, app, mid = world
    e.set_meta("lab_role", ROLE)

    async def go():
        c = await signed_in(app, "2")
        first = await c.get("/api/lab/replay/A1/frames")
        mark = {"if-none-match": first.headers["etag"]}
        again = await c.get("/api/lab/replay/A1/frames", headers=mark)
        e.set_meta("lab_role", "")
        return first.status_code, again.status_code, again.content, (await c.get("/api/lab/replay/A1/frames", headers=mark)).status_code
    assert run(go()) == (200, 304, b"", 403)


GAME = {"size": 3, "us": 4, "them": 2, "goals": 1, "assists": 1, "saves": 2, "shots": 3}


def test_typed_games_are_private_and_checked(world):
    e, lab, bridge, app, mid = world
    e.set_meta("lab_role", ROLE)

    async def go():
        one, two, three = [await signed_in(app, u) for u in "123"]
        send = lambda c, body, to="/api/lab/typed", **h: c.post(to, json=body, headers={"x-portal": "1", **h})
        saved = (await send(one, GAME)).json()
        assert len(saved) == 1 and saved[0]["goals"] == 1
        assert (await two.get("/api/lab/typed")).json() == []                                 # nobody else sees it
        await send(two, {}, f"/api/lab/typed/{saved[0]['id']}/remove")
        assert len((await one.get("/api/lab/typed")).json()) == 1                              # or can remove it
        assert (await send(three, GAME)).status_code == 403                                    # no role
        assert (await client(app).post("/api/lab/typed", json=GAME, headers={"x-portal": "1"})).status_code == 401
        assert (await one.post("/api/lab/typed", json=GAME, headers={"x-portal": ""})).status_code == 400   # sent by another website
        for wrong in ({"them": 4}, {"goals": 4}, {"saves": -1}, {"size": 9}):
            assert (await send(one, {**GAME, **wrong})).status_code in (400, 422)
        assert "A1" in (await one.get("/api/lab/board")).text and lab.db.execute("SELECT COUNT(*) FROM games").fetchone()[0] == 1   # Stat leaders don't count it
        assert (await send(one, {}, f"/api/lab/typed/{saved[0]['id']}/remove")).json() == []
        for _ in range(203):
            lab.type_in("9", "1", GAME)
        assert len(lab.typed("9", "1")) == 200
    run(go())


def test_open_lists_only_your_matches_that_take_replays(world):
    e, lab, bridge, app, mid = world
    inside = [p["user_id"] for p in e.players(mid)]
    assert [m["id"] for m in e.awaiting_replays(inside[0])] == [mid]
    assert e.awaiting_replays("nobody") == []
    e.wants_replays = lambda m, data=None: False                                              # full, too old or switched off
    assert e.awaiting_replays(inside[0]) == []


def test_training_waits_for_enough_games_and_a_quiet_server(world, monkeypatch):
    e, lab, bridge, app, mid = world
    for i in range(12):
        (lab.lessons / f"G{i}.npz").write_bytes(b"x")
    busy = {"9": e}
    for m in e.active_matches():
        e.set_result(m["id"], 0, "1")
    e._run("DELETE FROM entries")
    assert lab.ready_to_learn(busy)
    ran = []
    monkeypatch.setattr(lab, "_run", lambda *a: ran.append(a) or "done")
    run(lab.learn())
    assert len(ran) == 1 and not lab.ready_to_learn(busy)                                     # not again with the same games
    lab.clock = lambda: __import__("time").time() + 90000
    assert not lab.ready_to_learn(busy)                                                       # a day later, still nothing new


def test_a_worse_model_never_takes_over():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent / "inhouse" / "lab"))
    import learn
    assert learn.better([.3] * 10, [.2, .21] * 5) and not learn.better([.2] * 10, [.3] * 10)
    assert not learn.better([.2, .3] * 5, [.35, .149] * 5)                                     # a gain that could be luck
    assert not learn.fits({"w0": [1]}) and learn.fits(__import__("threat").MODEL)


def test_the_coach_app_can_only_send_its_own_players_replays(world, monkeypatch):
    e, lab, bridge, app, mid = world
    e.set_meta("lab_role", ROLE)
    players = [p["id"] for p in e.match_view(e.match(mid))["players"]]
    got = {"at": 0, "fits": len(players), "winner": 0, "score": [3, 1], "sure": True, "stats": {}, "picture": "replay:NEW", "replay": True, "rows": [{"name": "Stranger"}]}
    monkeypatch.setattr(replay, "parse", lambda data: {})
    monkeypatch.setattr(replay, "interpret", lambda props, who: got)
    monkeypatch.setattr(replay, "read", lambda data, who, full=False: got)
    added = []
    monkeypatch.setattr(e, "add_replay", lambda m, uid, reading, staff=False: added.append((m, uid)) or "counted")
    monkeypatch.setattr(e, "awaiting_replays", lambda uid: [{"id": mid, "from": 0, "to": None, "name": "Test #1"}] if uid == "2" else [])
    head = lambda key: {"Authorization": f"Bearer {key}", "X-Portal": "1"}

    async def go():
        async with client(app) as c:
            old, key = lab.app_key("9", "2"), lab.app_key("9", "2")
            send = lambda k: c.post("/api/lab/app/replay", content=b"x", headers=head(k))
            assert (await send("nonsense")).status_code == 401 and (await send("")).status_code == 401
            assert (await send(old)).status_code == 401                                        # a new key replaces the old one
            assert (await c.get("/api/lab/app/me", headers=head(key))).status_code == 200
            r = await send(key)
            assert r.status_code == 200 and r.json()["match"] == "Test #1" and added == [(mid, "2")]
            assert (await c.get("/api/lab/library", headers=head(key))).status_code == 401     # the key opens nothing else
            got["fits"] = len(players) // 2
            assert (await send(key)).status_code == 409 and len(added) == 1                    # somebody else's game
            bridge.held = {}
            assert (await send(key)).status_code == 403                                        # lost the role
            lab.app_forget("9", "2")
            assert (await send(key)).status_code == 401
    run(go())
    assert key_is_not_kept(lab)


def test_the_player_picks_who_sees_what_the_app_sends(world, monkeypatch):
    e, lab, bridge, app, mid = world
    e.set_meta("lab_role", ROLE)
    got = {"at": 0, "fits": 0, "winner": 0, "score": [3, 1], "sure": True, "stats": {}, "picture": "replay:AAA", "replay": True, "rows": [{"name": "Me"}, {"name": "Stranger"}]}
    monkeypatch.setattr(replay, "parse", lambda data: {})
    monkeypatch.setattr(replay, "interpret", lambda props, who: got)
    monkeypatch.setattr(e, "awaiting_replays", lambda uid: [])
    key = lab.app_key("9", "2")
    head = {"Authorization": f"Bearer {key}", "X-Portal": "1", "X-Me": "Me"}

    async def go():
        async with client(app) as c:
            send = lambda: c.post("/api/lab/app/replay", content=b"x", headers=head)
            pick = lambda how, h=head: c.post("/api/lab/app/seen", json={"how": how}, headers=h)
            assert (await c.get("/api/lab/app/me", headers=head)).json()["how"] == "me"
            assert (await send()).json()["own"] and lab.sharing("9", "2") == {}                 # only them until they pick
            assert (await pick("public")).json() == {"how": "public"} and lab.sharing("9", "2") == {}
            assert (await send()).json()["again"] and lab.sharing("9", "2") == {}               # sending it again doesn't open it
            got["picture"] = "replay:BBB"
            assert (await send()).json()["own"] and lab.sharing("9", "2") == {"BBB": "public"}
            assert (await pick("everyone")).status_code == 422
            assert (await pick("me", {"X-Portal": "1"})).status_code == 401 and lab.app_share("9", "2") == "public"
            assert lab.app_share("9", "1") == "me"                                              # nobody else's choice changed
    run(go())


def key_is_not_kept(lab):
    key = lab.app_key("9", "2")
    return key not in str(lab.db.execute("SELECT * FROM apps").fetchall()) and lab.app_user("9", key) == "2" and not lab.app_user("8", key)


def test_nothing_opens_until_you_join_the_beta(world):
    e, lab, bridge, app, mid = world

    async def go(uid, *steps):
        c = await signed_in(app, uid) if uid else client(app)
        out = []
        for s in steps:
            out.append((await c.post("/api/lab/beta", json={"on": s})).status_code if isinstance(s, bool) else (await c.get(f"/api/lab/{s}")))
        return out, (await c.get("/api/state")).json()["me"]
    for uid in "123":
        lab.join("9", uid, False)
    assert answers(app, "1", mid) == [403] * len(PATHS)                      # even staff opt in
    (offer, code, after), me = run(go("1", "beta", True, "status"))
    assert offer.json() == {"open": True, "on": False} and code == 200 and after.status_code == 200 and me["lab"]
    (offer, code), me = run(go("2", "beta", True))
    assert offer.json() == {"open": False, "on": False} and code == 403 and not me["lab"] and not me["lab_see"]   # no banner, and only the example if they open the page
    e.set_meta("lab_role", "everyone")
    (offer,), me = run(go("3", "beta"))
    assert offer.json()["open"] and me["lab_see"] and not me["lab"]
    (_, inside, _, outside), me = run(go("3", True, "status", False, "status"))
    assert inside.status_code == 200 and outside.status_code == 403 and not me["lab"]
    assert run(client_post(app)) == 401
    async def front():
        return (await client(app).get("/api/state")).json()["lab_out"]
    assert run(front())
    e.set_meta("lab_role", None)
    assert not run(front())   # signed out, the front page only offers it once it is open to more than staff
    lab.join("9", "3")
    assert answers(app, "3", mid) == [403] * len(PATHS)                      # joined, then staff closed it again


async def client_post(app):
    return (await client(app).post("/api/lab/beta", json={"on": True})).status_code


def test_rocket_league_ranks_come_from_one_staff_pc_and_only_for_players_here(world):
    e, lab, bridge, app, mid = world
    a, b, other = "a" * 32, "b" * 32, "c" * 32
    lab._save("9", mid, "B2", {"epoch": 6, "summary": "{}", "slim": "{}", "board": "{}", "rows": {}, "marks": {a: "2", b: "2"}}, b"")
    head = lambda key: {"Authorization": f"Bearer {key}", "X-Portal": "1"}

    async def go():
        boss, member = await signed_in(app, "1"), await signed_in(app, "2")
        assert (await member.post("/api/admin/lab/ranks", json={"on": True})).status_code == 403
        key = (await boss.post("/api/admin/lab/ranks", json={"on": True})).json()["key"]
        async with client(app) as c:
            assert [(await c.get(f"/static/tiers/{t}.png")).status_code for t in range(24)] == [200] * 23 + [404]
            send = lambda ranks, k=key: c.post("/api/lab/app/ranks", json={"ranks": ranks}, headers=head(k))
            for wrong in ("", "nonsense", lab.app_key("9", "1"), lab.app_key("9:ranks", "2")):     # a coach app's key, and one of somebody who isn't staff
                assert (await send({a: {"2": [15, 1, 1027, 50]}}, wrong)).status_code == 401
            assert (await c.get("/api/lab/library", headers=head(key))).status_code == 401
            got = (await c.get("/api/lab/app/ranks", headers=head(key))).json()
            assert sorted(got["marks"]) == [a, b]
            r = await send({a: {"2": [15, 1, 1027, 50], "3": [14, 0, 900, 50]}, b: {"2": [16, 0, 1100, 60]}, other: {"2": [1, 0, 100, 60]}})
            assert r.json() == {"kept": 2}
            for bad in ({a: {"2": [23, 0, 1, 1]}}, {a: {"4": [1, 0, 1, 1]}}, {"steam:1": {"2": [1, 0, 1, 1]}}, {a: {"2": ["<b>", 0, 1, 1]}}):
                assert (await send(bad)).status_code in (400, 409, 422)
            assert "real" not in (await c.get("/api/state")).json()                                # not for people who aren't signed in
            real = (await member.get("/api/state")).json()["real"]
            assert real == {"2": {"2": [16, 0, 1100, 60, [17, 10]], "3": [14, 0, 900, 50, [15, 10]]}}                  # two accounts: the one seen last
            assert (await member.post("/api/admin/lab/ranks", json={"on": False})).status_code == 403
            assert (await boss.post("/api/admin/lab/ranks", json={"on": False})).status_code == 200
            assert (await send({a: {"2": [15, 1, 1027, 50]}})).status_code == 401 and lab.real("9") == {}
    run(go())


def test_this_pc_and_the_site_make_the_same_fingerprint():
    import sys
    sys.path.insert(0, str(worker_path().parent))
    worker = pytest.importorskip("worker")
    assert worker.mark("steam:1") == "5a8081ecdfdfcdfccd6a17c7765c3263" and "steam" not in worker.mark("steam:1")


def test_everyone_signed_in_sees_the_example_and_nothing_real(world):
    e, lab, bridge, app, mid = world

    async def go():
        async with client(app) as c:
            for path in ("status", "library", "board"):
                assert (await c.get(f"/api/lab-example/{path}")).status_code == 401
        player = await signed_in(app, "3")                                                        # not staff, and hasn't joined
        get = lambda p: player.get(f"/api/lab-example/{p}")
        games = (await get("library")).json()["games"]
        assert len(games) == 12 and (await get("status")).json()["name"]
        for p in ("board", "groups", "group/101", "match/101", "made", "ranks", "typed", "open", "app", f"replay/{games[0]['id']}", f"replay/{games[0]['id']}/frames"):
            assert (await get(p)).status_code == 200, p
        guid = lab.db.execute("SELECT guid FROM games").fetchone()
        for p in (f"replay/{guid[0]}" if guid else "replay/x", f"match/{mid}", "../lab.db", "%2e%2e/worker", "library.gz"):
            assert (await get(p)).status_code == 404, p
        assert (await player.post("/api/lab-example/typed", json={})).status_code == 403
        assert (await player.post("/api/lab/beta", json={"on": True})).status_code == 403         # staff only for now
        for p in ("library", "board", "groups", "ranks", "status"):
            assert (await player.get(f"/api/lab/{p}")).status_code == 403
    run(go())


def test_a_game_that_already_counts_can_be_added_again_for_its_3d_view(world, monkeypatch):
    e, lab, bridge, app, mid = world
    players = [p["id"] for p in e.match_view(e.match(mid))["players"]]
    got = {"at": 0, "fits": len(players), "winner": 1, "score": [0, 9], "sure": True, "stats": {}, "picture": "replay:C3", "replay": True}
    count(e, mid, "C3")                                             # counts, but its 3D view was never made
    kept, added = [], []
    monkeypatch.setattr(replay, "read", lambda data, who, full=False: kept.append(full) or got)
    monkeypatch.setattr(e, "add_replay", lambda *a: added.append(a) or "counted")
    before = e.match(mid)["data"]

    async def go():
        c = await signed_in(app, players[0])
        send = lambda: c.post(f"/api/matches/{mid}/replays", content=b"x", headers={"X-Portal": "1"})
        r = await send()
        assert r.status_code == 200 and r.json()["again"] and kept == [True] and not added
        assert e.match(mid)["data"] == before                       # the result is left alone
        put(lab, mid=mid, guid="C3")                                # once it's in, it goes the normal way, which refuses it
        r = await send()
        assert "again" not in r.json() and len(added) == 1
        got["picture"] = "replay:OTHER"                             # and so does a new game
        r = await send()
        assert r.status_code == 200 and "again" not in r.json() and len(added) == 2
    run(go())


def ranked(monkeypatch, *names, guid="R1", saved=""):
    """Every upload is this game, which isn't from a 6mans match."""
    monkeypatch.setattr(replay, "parse", lambda data: {"PlayerName": saved, "MatchGUID": guid, "Team0Score": 2, "Team1Score": 1,
                                                       "PlayerStats": [{"Name": n, "Team": i % 2} for i, n in enumerate(names)]})


def test_a_ranked_game_is_kept_for_its_player_only(world, monkeypatch):
    e, lab, bridge, app, mid = world
    e.set_ign("2", "Zippy")
    ranked(monkeypatch, "zippy", "Stranger")
    before = e.match(mid)["data"]
    answer = {"epoch": 9, "summary": '{"id": "R1"}', "slim": "{}", "board": "", "marks": {}, "rows": {"2": '{"id": "R1", "site": null}'}}
    monkeypatch.setattr(lab, "_read", lambda job: (answer, gzip.compress(b"frames"), b"lesson"))

    async def go():
        two, one = await signed_in(app, "2"), await signed_in(app, "1")
        e.set_meta("lab_role", ROLE)
        add = lambda c, q="": c.post(f"/api/lab/replay{q}", content=b"x", headers={"X-Portal": "1"})
        r = (await add(two)).json()
        assert r["own"] and not r["again"] and (await two.get("/api/lab/own")).json() == {"waiting": 1, "failed": 0}
        assert (await add(two)).json()["again"]
        assert await lab.step({"9": e})
        assert (await two.get("/api/lab/own")).json()["waiting"] == 0 and not list(lab.waiting.iterdir())
        games = (await two.get("/api/lab/library")).json()["games"]
        assert [g["id"] for g in games][0] == "R1" and (await two.get("/api/lab/status")).json()["count"] == len(games)
        for part in ("", "/frames"):
            assert (await two.get(f"/api/lab/replay/R1{part}")).status_code == 200
            assert (await one.get(f"/api/lab/replay/R1{part}")).status_code == 404                # staff, but it isn't theirs
        assert "R1" not in (await one.get("/api/lab/library")).text + (await two.get("/api/lab/board")).text + (await two.get("/api/lab/groups")).text
        assert e.match(mid)["data"] == before
        await one.post("/api/lab/own/R1/remove", json={})
        assert (await two.get("/api/lab/replay/R1")).status_code == 200                           # nobody else can remove it
        await two.post("/api/lab/own/R1/remove", json={})
        assert (await two.get("/api/lab/replay/R1")).status_code == 404 and not list(lab.lessons.iterdir())
        assert (await add(client(app))).status_code == 401
    run(go())


def test_the_lab_asks_who_you_are_once(world, monkeypatch):
    e, lab, bridge, app, mid = world
    ranked(monkeypatch, "Alt", "Stranger", saved="Alt")

    async def go():
        c = await signed_in(app, "1")
        add = lambda q="": c.post(f"/api/lab/replay{q}", content=b"x", headers={"X-Portal": "1"})
        assert (await add()).json() == {"who": ["Alt", "Stranger"], "saved": "Alt"} and not list(lab.waiting.iterdir())
        assert "who" in (await add("?me=Nobody")).json()
        assert (await add("?me=Alt")).json()["own"] and json.loads(next(lab.waiting.glob("*.json")).read_text())["rows"] == [{"name": "Alt", "id": "1"}]
        ranked(monkeypatch, "Alt", "Other", guid="R2")
        assert (await add()).json()["own"]
        ranked(monkeypatch, "Alt", "Alt", guid="R3")
        assert (await add("?me=Alt")).status_code == 409
        monkeypatch.setattr("inhouse.lab.OWN_WAIT", 2)
        ranked(monkeypatch, "Alt", "Other", guid="R4")
        assert (await add()).status_code == 429
    run(go())


def test_own_games_can_be_shared(world, monkeypatch):
    e, lab, bridge, app, mid = world
    e.set_ign("2", "Zippy")
    line = json.dumps({"id": "R1", "site": None, "epoch": 9, "playlist": "Ranked Duel", "map": "Mannfield", "score": [2, 1], "h": "coaching", "players": [{"id": "x", "name": "zippy", "team": 0}]})
    monkeypatch.setattr(lab, "_read", lambda job: ({"epoch": 9, "summary": '{"id": "R1"}', "slim": "{}", "board": "", "marks": {}, "rows": {"2": line}}, gzip.compress(b"frames"), b""))
    lab.burst.left = lambda: 500

    async def go():
        two, one = await signed_in(app, "2"), await signed_in(app, "1")
        e.set_meta("lab_role", ROLE)
        post = lambda c, path, **k: c.post(f"/api/lab/{path}", headers={"X-Portal": "1"}, **k)
        opens = lambda c: c.get("/api/lab/replay/R1")
        ranked(monkeypatch, "zippy", "Stranger")
        assert (await post(two, "replay?share=everyone", content=b"x")).status_code == 422
        assert (await post(two, "replay?share=public", content=b"x")).json()["own"]
        assert (await one.get("/api/lab/shared")).json() == []                                    # not before it's been read
        assert await lab.step({"9": e})
        listed = (await one.get("/api/lab/shared")).json()
        assert listed == [{"id": "R1", "epoch": 9, "playlist": "Ranked Duel", "map": "Mannfield", "score": [2, 1], "by": e.user_view("2")["name"], "players": [["zippy", 0]]}]
        assert (await opens(one)).status_code == 200 and (await one.get("/api/lab/replay/R1/frames")).status_code == 200
        assert (await one.get("/api/lab/own/R1")).json()["mine"] is False and (await two.get("/api/lab/own/R1")).json() == {"mine": True, "how": "public"}
        assert (await post(one, "own/R1/share", json={"how": "me"})).status_code == 404           # only its owner decides
        await post(two, "own/R1/share", json={"how": "unlisted"})
        assert (await one.get("/api/lab/shared")).json() == [] and (await opens(one)).status_code == 200
        assert (await two.get("/api/lab/library")).json()["shared"] == {"R1": "unlisted"}
        await post(two, "own/R1/share", json={"how": "me"})
        assert (await opens(one)).status_code == 404 and (await opens(two)).status_code == 200
        await post(two, "own/R1/share", json={"how": "public"})
        await post(two, "own/R1/remove", json={})
        assert (await opens(one)).status_code == 404 and not lab.sharing("9", "2")
        assert (await client(app).get("/api/lab/shared")).status_code == 401
    run(go())


def test_one_player_cant_use_up_the_servers_speed(world, monkeypatch):
    from inhouse.lab import Burst
    e, lab, bridge, app, mid = world
    now, used, read = [1000.0], [0.0], []

    def reading(job):
        read.append((job["own"], job["guid"]))
        used[0] += 2.5
        return {"epoch": 1, "summary": "{}", "rows": {job["own"]: "{}"}}, b"f", b""
    monkeypatch.setattr(lab, "_read", reading)
    lab.clock, lab.burst = lambda: now[0], Burst(lambda: now[0], lambda: used[0])
    for i in range(4):
        lab.hold_own(b"x", "9", "1", f"A{i}", "Alt")
    step = lambda: run(lab._step_own({"9": e}))
    assert step() and not step()                                                              # the first goes at once, the rest wait
    now[0] += 30
    lab.hold_own(b"x", "9", "2", "B0", "Bo")
    assert step() and read[-1] == ("2", "B0") and not step()                                  # someone else doesn't wait for them all
    now[0] += 290
    for _ in range(40):
        step()
        now[0] += 5
    assert len(read) == 5 and lab.burst.left() >= Burst.KEEP - 2.5                            # all read, with speed to spare
    now[0] += 1e6
    assert lab.burst.left() == Burst.MOST


def test_five_people_can_send_a_lot_at_once(world, monkeypatch):
    from inhouse.lab import Burst
    e, lab, bridge, app, mid = world
    monkeypatch.setattr("inhouse.lab.OWN_ROOM", 50000)
    people, now, used, read = "12345", [1000.0], [0.0], []
    for uid in people:  # each sends until they're told to wait, one after the other
        for i in range(30):
            if not lab.own_full("9", uid):
                lab.hold_own(b"x" * 1000, "9", uid, f"{uid}-{i}", "Alt")
    assert all(lab.own_waiting("9", uid) for uid in people)                                   # everyone gets in

    def reading(job):
        read.append(job["own"])
        used[0] += 2.5
        return {"epoch": 1, "summary": "{}", "rows": {job["own"]: "{}"}}, b"f", b""
    monkeypatch.setattr(lab, "_read", reading)
    lab.clock, lab.burst = lambda: now[0], Burst(lambda: now[0], lambda: used[0])
    while len(read) < 5:
        run(lab._step_own({"9": e}))
        now[0] += 5
    assert sorted(read) == list(people)                                                       # one each before anybody's second


def test_own_games_make_room_before_any_6mans_game(world):
    e, lab, bridge, app, mid = world
    for uid, n in (("1", 1), ("2", 3)):
        for i in range(n):
            lab._save_own("9", uid, f"{uid}{i}", {"epoch": i, "summary": "{}", "rows": {uid: "{}"}}, b"x" * 1000)
    lab.size = lambda: 10 + lab.db.execute("SELECT COUNT(*) FROM own").fetchone()[0]
    lab.budget = 12
    lab._make_room("9", "")
    assert sorted(r[0] for r in lab.db.execute("SELECT guid FROM own")) == ["10", "22"] and lab.has("9", "A1")


def test_own_games_that_cant_be_read_are_given_up_on_and_never_block_a_match(world, monkeypatch):
    e, lab, bridge, app, mid = world
    lab.hold_own(b"x", "9", "1", "BAD", "Alt")
    count(e, mid, "M2")
    (lab.waiting / "M2.replay").write_bytes(b"x")
    (lab.waiting / "M2.json").write_text(json.dumps({"guid": "M2", "rows": [], "tries": 0}))
    order = []
    def read(job):
        order.append(job["guid"])
        raise RuntimeError("bad file")
    monkeypatch.setattr(lab, "_read", read)
    async def go():
        for _ in range(9):
            await lab.step({"9": e})
    run(go())
    assert order == ["M2"] * 3 + ["BAD"] * 3 and lab.failed == {("9", "1"): 1} and not list(lab.waiting.iterdir())


def test_the_lab_shows_queues_and_your_own_match(world):
    e, lab, bridge, app, mid = world

    async def go():
        assert (await client(app).get("/api/waiting")).status_code == 401
        one = await signed_in(app, "1")
        got = (await one.get("/api/waiting")).json()
        assert got["match"]["id"] == e.active_match_of("1")["id"] and got["match"]["phase"] == "live"
        e.db.execute("UPDATE matches SET phase='cancelled' WHERE id=?", (got["match"]["id"],))
        got = (await one.get("/api/waiting")).json()
        q = got["queues"][0]
        assert got["match"] is None and q["n"] == 0 and not q["mine"]
        e.join(q["id"], "1")
        q = (await one.get("/api/waiting")).json()["queues"][0]
        assert q["n"] == 1 and q["mine"] and q["size"] > 1
        for uid in range(4, 3 + q["size"]):
            e.join(q["id"], uid)
        m = (await one.get("/api/waiting")).json()["match"]
        assert m["phase"] == "ready" and m["ready"] is False and m["deadline"]
        e.ready(m["id"], "1")
        assert (await one.get("/api/waiting")).json()["match"]["ready"] is True
    run(go())


def test_wins_to_the_next_rocket_league_rank():
    from inhouse.lab.tiers import STARTS, to_next
    assert to_next([15, 1, 1027, 0], STARTS["2"]) == [16, 5] and to_next([15, 3, 1070, 0], STARTS["2"]) == [16, 1]
    assert to_next([0, 0, 600], STARTS["2"]) is None and to_next([22, 0, 1900], STARTS["2"]) is None


def contested(hits):
    """A game where player 1 was "beaten" to the ball at 10 seconds."""
    who = lambda i, team: {"id": f"discord:{i}", "name": i, "team": team, "h": {"beaten": [10.0]} if i == "1" else {}}
    return {"id": "A1", "players": [who("1", 0), who("2", 0), who("3", 1)], "hits": [["discord:3", 1, 0], *hits]}


@pytest.mark.parametrize("hits,kept", [
    ([["discord:3", 10.1, 9], ["discord:3", 11, 1]], True),       # they got there first and it was dangerous
    ([["discord:3", 10.1, 9], ["discord:1", 10.4, 1]], False),    # you touched it too
    ([["discord:3", 10.1, 9], ["discord:2", 11.5, 1]], False),    # a teammate had it straight back
    ([["discord:3", 10.1, 1], ["discord:3", 13, 1]], False),      # nothing came of it
    ([["discord:1", 9.9, 5]], False)])                            # you won it
def test_a_ball_you_won_is_not_a_mistake(hits, kept):
    from inhouse.lab import library
    g = library.fair(contested(hits))
    assert g["players"][0]["h"]["beaten"] == ([10.0] if kept else []) and library.fair(json.loads(json.dumps(g))) == g


def test_games_from_before_lose_their_unfair_mistakes_once(tmp_path):
    from inhouse.lab import library
    lab, g, z = Lab(tmp_path), contested([["discord:1", 9.9, 5]]), lambda x: gzip.compress(json.dumps(x).encode())
    put(lab)
    lab.db.execute("UPDATE games SET summary=?, slim=?", (z(g), z({"id": "A1", "players": g["players"]})))
    put(lab, guid="ODD")          # one that can't be worked out is left alone
    lab.db.execute("DELETE FROM lines WHERE guid='A1'")
    lab.db.execute("PRAGMA user_version=0")
    lab.db.commit()
    lab.db.close()
    for _ in range(2):
        lab = Lab(tmp_path)
        summary, slim = lab.db.execute("SELECT summary, slim FROM games WHERE guid='A1'").fetchone()
        for x in (summary, slim):
            assert json.loads(gzip.decompress(x))["players"][0]["h"]["beaten"] == []
        assert lab.unlifted and lab.db.execute("PRAGMA user_version").fetchone()[0] == 1 and lab.db.execute("SELECT COUNT(*) FROM games").fetchone()[0] == 2
        lab.db.close()


@pytest.mark.parametrize("packed", [False, True])
def test_kickoffs_from_before_get_their_height(packed):
    from inhouse.lab import library
    t, rows = list(range(0, 6000, 100)), [(0, 10 * i, 90 + 7 * i, -3) for i in range(60)]
    head = {"n": 60, "stride": 4, "t": t, **({"pack": 1} if packed else {})}
    if packed:
        steps = [(row[c] - (rows[i - 1][c] if i else 0)) % 65536 for c in range(4) for i, row in enumerate(rows)]
        data = bytes(s & 255 for s in steps) + bytes(s >> 8 for s in steps)
    else:
        data = b"".join(struct.pack("<4h", *r) for r in rows)
    j = json.dumps(head).encode()
    blob = gzip.compress(struct.pack("<I", len(j)) + j + data)
    g = {"kicks": [{"rt": 0, "path": [[0, 0], [0, 40]]}, {"rt": 0, "path": []}]}
    assert library.lift(g, blob) and g["kicks"][0]["path"] == [[0, 0, 90], [0, 40, 118]]
    assert not library.lift(g, blob) and not library.lift({"kicks": [{"rt": 0, "path": [[0, 0]]}]}, None)


def test_older_games_get_heights_one_at_a_time_and_only_once(tmp_path):
    lab = Lab(tmp_path)
    put(lab)
    put(lab, guid="ODD")
    lab.db.execute("PRAGMA user_version=1")
    lab.db.close()
    lab = Lab(tmp_path)
    assert len(lab.unlifted) == 2
    while lab.unlifted:
        assert lab.db.execute("PRAGMA user_version").fetchone()[0] == 1
        lab._lift_next()
    assert lab.db.execute("PRAGMA user_version").fetchone()[0] == 3 and lab.db.execute("SELECT COUNT(*) FROM games").fetchone()[0] == 2
    lab.db.close()
    lab = Lab(tmp_path)
    assert not lab.unlifted
    lab.db.close()


def test_account_codes_are_never_shown_as_names(tmp_path):
    from inhouse.lab import library
    known, new, lab = "ef6a" * 8, "8958" * 8, Lab(tmp_path)

    def players(*pairs):
        return [{"id": library.guest(f"epic:{code}"), "name": name, "platform": "epic"} for code, name in pairs]

    def save(guid, epoch, people):
        text = json.dumps({"id": guid, "players": people})
        lab._save_own("9", "2", guid, {"epoch": epoch, "summary": text, "rows": {"2": json.dumps({"id": guid, "players": [{k: p[k] for k in ("id", "name")} for p in people]})}}, b"")

    def names(guid, column):
        return [p["name"] for p in json.loads(gzip.decompress(lab.db.execute(f"SELECT {column} FROM own WHERE guid=?", (guid,)).fetchone()[0]))["players"]]
    save("OLD", 5, players((known, known), (new, new)))  # saved before this was looked after
    save("NAMED", 6, players((known, "Marlow")))
    put(lab)
    text = gzip.compress(json.dumps({"players": players((new, new))}).encode())
    lab.db.execute("UPDATE games SET summary=?, slim=?", (text, text))
    lab.db.execute("UPDATE lines SET line=?", (text,))
    lab.db.execute("PRAGMA user_version=2")
    lab.db.close()
    lab = Lab(tmp_path)
    while lab.unlifted:
        lab._lift_next()
    nobody = library.unnamed(library.guest(f"epic:{new}"))
    assert names("OLD", "summary") == names("OLD", "line") == ["Marlow", nobody] and names("NAMED", "line") == ["Marlow"]
    save("NEXT", 7, players((known, library.unnamed(library.guest(f"epic:{known}"))), (new, nobody)))  # what the worker writes now
    assert names("NEXT", "summary") == names("NEXT", "line") == ["Marlow", nobody]
    for table, columns in (("own", ("summary", "line")), ("games", ("summary", "slim")), ("lines", ("line",))):
        for column in columns:
            for (raw,) in lab.db.execute(f"SELECT {column} FROM {table}"):
                assert known.encode() not in gzip.decompress(raw) and new.encode() not in gzip.decompress(raw)
    lab.db.close()


def test_matches_show_what_they_did_to_your_rank_and_where_else_they_are(world):
    e, lab, bridge, app, mid = world
    a, b, here, gone = "a" * 32, "b" * 32, "D1" * 16, "E2" * 16
    lab._save("9", mid, "B2", {"epoch": 6, "summary": "{}", "slim": "{}", "board": "{}", "rows": {}, "marks": {a: "2", b: "3"}}, b"")
    lab._save_own("9", "2", here, {"epoch": 7, "summary": "{}", "rows": {"2": json.dumps({"id": here})}}, b"")
    ball = "5f049816-caaf-4976-b255-2e2ce6c43cdd"
    e.set_meta("lab_role", ROLE)
    bridge.held = {"2": [ROLE], "3": [ROLE]}

    async def go():
        boss, member, other = await signed_in(app, "1"), await signed_in(app, "2"), await signed_in(app, "3")
        key = (await boss.post("/api/admin/lab/ranks", json={"on": True})).json()["key"]
        head = {"Authorization": f"Bearer {key}", "X-Portal": "1"}
        async with client(app) as c:
            send = lambda **x: c.post("/api/lab/app/ranks", json={"ranks": {a: {"2": [15, 1, 1046, 50]}}, **x}, headers=head)
            assert (await send()).status_code == 200                                          # from before matches were sent along
            move = ["2", [15, 1, 1036], [15, 2, 1046]]
            assert (await send(games={a: {here: move, gone: move}, b: {here: move}}, ball={here: ball, gone: ball})).status_code == 200
            for bad in ({"games": {a: {"<b>": move}}}, {"games": {a: {here: ["4", None, [1, 1, 1]]}}}, {"ball": {here: "javascript:alert(1)"}}):
                assert (await send(**bad)).status_code in (400, 409, 422)
        got = await member.get("/api/lab/library")
        mine = got.json()
        assert mine["mmr"] == {here: [[15, 1, 1036], [15, 2, 1046]]} and mine["ball"] == {here: ball}
        theirs = (await other.get("/api/lab/library")).json()
        assert theirs["mmr"] == {} and theirs["ball"] == {}                                   # somebody else's own game stays theirs
        assert (await member.get(f"/api/lab/ball/{here}")).json() == {"id": ball} and (await other.get(f"/api/lab/ball/{here}")).json() == {"id": None}
        assert lab.places("9", "2")[here] == 0
        lab.real_forget("9")
        assert (await member.get("/api/lab/library")).json()["mmr"] == {}
    run(go())


def test_everyones_rank_comes_with_a_ranked_match_from_the_app(world):
    e, lab, bridge, app, mid = world
    a, x, here, gone = "a" * 32, "c" * 32, "D1" * 16, "E2" * 16
    lab._save("9", mid, "B2", {"epoch": 6, "summary": "{}", "slim": "{}", "board": "{}", "rows": {}, "marks": {a: "3"}}, b"")
    lab._save_own("9", "2", here, {"epoch": 7, "summary": "{}", "rows": {"2": json.dumps({"id": here})}}, b"")
    e.set_meta("lab_role", ROLE)
    bridge.held = {"2": [ROLE], "3": [ROLE]}
    people = {"d" * 32: ["1" * 12, [15, 0, 999], [15, 1, 1008], True], a: ["2" * 12, None, [14, 2, 953], False], x: ["3" * 12, [14, 2, 963], [14, 2, 953], False]}

    async def go():
        member, other = await signed_in(app, "2"), await signed_in(app, "3")
        head = {"Authorization": f"Bearer {lab.app_key('9', '2')}", "X-Portal": "1"}
        async with client(app) as c:
            send = lambda games, h=head: c.post("/api/lab/app/matchranks", json={"games": games}, headers=h)
            assert (await send({here: people, gone: people})).json() == {"kept": [here]}                    # only matches they have here
            assert (await send({here: people}, {**head, "Authorization": "Bearer nonsense"})).status_code == 401
            two = {k: [*v[:3], True] for k, v in people.items()}
            for bad in ({"<b>": people}, {here: {"steam:1": people[a]}}, {here: {a: ["2" * 12, None, [23, 0, 1], False]}}, {here: two}, {here: {f"{n:032x}": people[x] for n in range(9)}}):
                assert (await send(bad)).status_code in (400, 409, 422)
        got = (await member.get(f"/api/lab/ranks/{here}")).json()
        assert got["discord:2"] == {"list": 1, "before": [15, 0, 999], "after": [15, 1, 1008]} and got["discord:3"]["after"] == [14, 2, 953] and got["guest:" + "3" * 12]["before"] == [14, 2, 963]
        assert (await other.get(f"/api/lab/ranks/{here}")).json() == {}                                     # their own game stays theirs
        lab.db.execute("INSERT OR REPLACE INTO ranked VALUES('9','2',?,?)", (here, '{"l":"Doubles"}'))      # the MMR graph: theirs to see, until they make the game public
        line = [[7, "Ranked Doubles", [15, 0, 999], [15, 1, 1008], here]]
        assert (await member.get("/api/lab/mmr/2")).json() == {"games": line} and (await other.get("/api/lab/mmr/2")).json() == {"games": []}
        assert (await member.get("/api/lab/library")).json()["mmr"] == {here: [[15, 0, 999], [15, 1, 1008]]}
        lab.db.execute("INSERT OR REPLACE INTO shared VALUES('9',?,'2','public')", (here,))
        assert (await other.get("/api/lab/mmr/2")).json() == {"games": line}
        assert (await client(app).get(f"/api/lab/ranks/{here}")).status_code == 401
    run(go())


def test_an_app_isnt_told_its_disconnected_while_the_bot_is_starting():
    from types import SimpleNamespace

    from inhouse.bot import Server
    from inhouse.here import Unsure
    for ready in (True, False):
        b = SimpleNamespace(members={}, guild=None, client=SimpleNamespace(is_ready=lambda: ready))
        with pytest.raises(Unsure):
            run(Server.member(b, "2"))
