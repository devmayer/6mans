import asyncio
import re
import shutil
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from inhouse import assets, replay
from inhouse.engine import Engine
from inhouse.rating import rank_icon
from inhouse.web import create_app


class Bridge:
    people = {"1": "Staffer", "2": "Player", "3": "Third"}

    async def member(self, uid):
        return {"name": self.people[uid], "avatar": "", "staff": uid == "1"} if uid in self.people else None

    async def check_roles(self, qid, uid):
        pass

    def channels(self):
        return [{"id": "50", "name": "queue"}]

    def voice_channels(self):
        return [{"id": "60", "name": "Lobby"}]

    def roles(self):
        return []


class FakeDemo:
    def logins(self):
        return [{"id": i, "name": n} for i, n in Bridge.people.items()]


def settings(**kw):
    return SimpleNamespace(**{"app_name": "Test", "secret": "s" * 40, "public_url": "http://test", "public_view": False,
                              "client_id": "cid", "client_secret": "x", "demo": False, **kw})


def run(coro):
    return asyncio.run(coro)


def client(app, header=True):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test",
                             headers={"x-portal": "1"} if header else {})


async def signed_in(app, uid):
    c = client(app)
    assert (await c.post("/api/demo/login", json={"user_id": uid})).status_code == 200
    return c


def test_a_starting_bot_doesnt_look_like_being_signed_out():
    from inhouse.here import Unsure

    class Starting(Bridge):
        up = True

        async def member(self, uid):
            if not self.up:
                raise Unsure
            return await super().member(uid)

    async def go():
        bridge = Starting()
        app = create_app(Engine(), bridge, settings(), demo=FakeDemo())
        c = await signed_in(app, "1")
        bridge.up = False
        for path in ("/api/state", "/api/matches", "/api/players", "/api/events"):
            r = await c.get(path)
            assert r.status_code == 503 and "starting up" in r.json()["error"], path
        assert (await client(app).get("/api/matches")).status_code == 401  # strangers are still strangers
        bridge.up = True
        assert (await c.get("/api/state")).json()["me"]["id"] == "1"
        assert (await c.get("/api/matches")).status_code == 200
    run(go())


def test_strangers_see_that_a_match_is_on_but_not_who_is_in_it():
    async def go():
        e = Engine()
        q = e.create_queue("Q", {"team_size": 1, "ready_seconds": 0}, "1")
        for uid in ("1", "2"):
            e.upsert_user(uid, "Secret" + uid)
            e.join(q, uid)
        got = await client(create_app(e, Bridge(), settings())).get("/api/state")
        assert [(m["queue"], set(m)) for m in got.json()["playing"]] == [
            ("Q", {"id", "queue", "phase", "created_at", "live_at"})]
        assert "Secret" not in got.text
    run(go())


def test_everything_is_closed_to_strangers():
    async def go():
        e = Engine()
        q = e.create_queue("Q", {"team_size": 1}, "1")
        c = client(create_app(e, Bridge(), settings()))
        state = (await c.get("/api/state")).json()
        assert state["locked"] and not {"queues", "active", "recent"} & set(state)
        assert state["playing"] == []
        assert state["boards"] == [{"id": q, "name": "Q"}]
        old = e.create_queue("Old", {"team_size": 1}, "1")
        e.archive_queue(old, "1")
        assert (await c.get(f"/api/queues/{q}/leaderboard")).json()["queue"]["name"] == "Q"  # this one is open
        assert (await c.get(f"/api/queues/{old}/leaderboard")).status_code in (401, 404, 409)
        for name in ("guide", "changelog"):
            assert (await c.get(f"/api/pages/{name}")).json()["text"].startswith("# ")
        assert (await c.get("/api/pages/..%2fweb")).status_code == 404
        for path in ("/api/matches", "/api/matches/1", "/api/matches/1/players", "/api/matches/export", "/api/players", "/api/players/1", "/api/compare/1/2", "/api/events"):
            assert (await c.get(path)).status_code == 401, path
        assert (await c.post(f"/api/queues/{q}/join")).status_code == 401
        assert (await c.get("/api/admin")).status_code == 403
        assert (await c.post("/api/demo/login", json={"user_id": "1"})).status_code in (404, 405)
        assert (await c.get("/static/..%2fweb.py")).text.startswith("<!doctype html>")  # the page, never source
    run(go())


def test_every_staff_route_rejects_players():
    async def go():
        e = Engine()
        q = e.create_queue("Q", {"team_size": 1}, "1")
        app = create_app(e, Bridge(), settings(), FakeDemo())
        c = await signed_in(app, "2")
        queue = {"name": "x", "config": {}}
        calls = [("GET", "/api/admin", None), ("POST", "/api/admin/queues", queue), ("PUT", f"/api/admin/queues/{q}", queue),
                 ("DELETE", f"/api/admin/queues/{q}", None), ("POST", f"/api/admin/queues/{q}/season", None),
                 ("GET", "/api/admin/activity", None), ("GET", "/api/admin/log", None), ("POST", f"/api/admin/queues/{q}/lock", None),
                 ("POST", f"/api/admin/queues/{q}/unlock", None),
                 ("POST", f"/api/admin/queues/{q}/clear", None), ("PUT", "/api/admin/ranks", {"ranks": []}),
                 ("POST", f"/api/admin/queues/{q}/mmr", {"user_id": "2", "mmr": 9}),
                 ("POST", "/api/admin/bans", {"user_id": "1", "minutes": 5}), ("DELETE", "/api/admin/bans/1", None),
                 ("POST", "/api/admin/matches/1/result", {"result": "tie"}),
                 ("POST", "/api/admin/matches/1/replace", {"out": "1", "new": "2"}),
                 ("POST", f"/api/admin/queues/{q}/stats", {"users": [], "stat": "mmr", "action": "reset"}),
                 ("GET", f"/api/admin/queues/{q}/sheet", None), ("POST", f"/api/admin/queues/{q}/sheet", {"text": ""}),
                 ("POST", f"/api/admin/queues/{q}/link", {}), ("POST", "/api/admin/serverwide", {}), ("POST", "/api/admin/news", {}), ("POST", "/api/admin/lab", {}), ("POST", "/api/admin/lab/ranks", {"on": True}),
                 ("POST", "/api/admin/transfer", {"source": 1, "target": 1, "how": "copy"}),
                 ("POST", "/api/admin/matches/1/sub", {"out": "1", "new": "2"})]
        tested = {(m, p) for m, p, _ in calls}
        assert len(tested) == sum("/api/admin" in getattr(r, "path", "") for r in app.routes)
        for method, path, body in calls:
            assert (await c.request(method, path, json=body)).status_code == 403, path
    run(go())


def test_forged_requests_are_refused():
    async def go():
        app = create_app(Engine(), Bridge(), settings(), FakeDemo())
        assert (await client(app, header=False).post("/api/demo/login", json={"user_id": "1"})).status_code == 400
    run(go())


def test_play_a_match_through_the_portal():
    async def go():
        e = Engine()
        app = create_app(e, Bridge(), settings(), FakeDemo())
        a, b = await signed_in(app, "1"), await signed_in(app, "2")
        made = await a.post("/api/admin/queues", json={"name": "Duel", "config": {"team_size": 1, "best_of": 1}, "channel_id": "50"})
        q = made.json()["id"]
        assert (await a.post("/api/admin/queues", json={"name": "D", "config": {}, "channel_id": "9"})).status_code == 409
        bad = {"name": "D", "config": {"lobby_channel_id": "50"}}
        assert (await a.post("/api/admin/queues", json=bad)).status_code == 409
        for c in (a, b):
            assert (await c.post(f"/api/queues/{q}/join")).status_code == 200
        mid = (await a.get("/api/state")).json()["me"]["match"]["id"]
        for c in (a, b):
            await c.post(f"/api/matches/{mid}/ready")
        assert set((await a.get(f"/api/matches/{mid}/players")).json()["players"]) == {"1", "2"}
        for c in (a, b):
            assert (await c.post(f"/api/matches/{mid}/vote", json={"kind": "winner", "choice": "0"})).status_code == 200
        assert (await b.get(f"/api/matches/{mid}")).json()["winner"] == 0
        assert len((await b.get(f"/api/queues/{q}/leaderboard")).json()["players"]) == 2
        assert (await a.post(f"/api/admin/matches/{mid}/result", json={"result": "cancel"})).status_code == 200
        assert (await b.get("/api/matches")).json()["matches"] == []
        assert (await b.get("/api/players/2")).status_code == 200
        assert (await a.get("/api/admin")).status_code == 200
    run(go())


def test_discord_sign_in(monkeypatch):
    real = httpx.AsyncClient
    who = {"id": "2"}

    def discord(request):
        path = request.url.path
        return httpx.Response(200, json={"access_token": "t"} if path.endswith("token") else [] if path.endswith("guilds") else who)

    async def go():
        c = client(create_app(Engine(), Bridge(), settings()))
        monkeypatch.setattr("inhouse.web.httpx.AsyncClient", lambda **k: real(transport=httpx.MockTransport(discord)))
        assert "failed" in (await c.get("/auth/callback?code=x&state=forged")).headers["location"]
        for uid, lands in (("99", "/"), ("2", "/")):
            who["id"] = uid
            url = (await c.get("/auth/login")).headers["location"]
            state = parse_qs(urlparse(url).query)["state"][0]
            back = await c.get("/auth/callback", params={"code": "x", "state": state})
            assert back.headers["location"] == lands
        for asked, lands in (("82", "/match/82"), ("0", "/")):  # back to the match they wanted to open
            url = (await c.get("/auth/login", params={"match": asked})).headers["location"]
            state = parse_qs(urlparse(url).query)["state"][0]
            assert (await c.get("/auth/callback", params={"code": "x", "state": state})).headers["location"] == lands
        assert (await c.get("/auth/login", params={"match": "//evil.example"})).status_code == 422
        assert (await c.get("/api/state")).json()["me"]["name"] == "Player"
        await c.post("/auth/logout")
        assert (await c.get("/api/state")).json()["me"] is None
    run(go())


def test_the_discord_card_keeps_working_when_discord_does_not(monkeypatch):
    real, asked, up = httpx.AsyncClient, [], [True]

    def discord(request):
        asked.append(request.url.path)
        return httpx.Response(200, json={"guild": {"id": "42", "name": "Our <server>", "icon": "abc", "description": None}, "approximate_member_count": 9,
                                         "approximate_presence_count": 3}) if up[0] else httpx.Response(429)

    async def go(works):
        up[0] = works
        app = create_app(Engine(), Bridge(), settings())
        async with client(app) as c:
            monkeypatch.setattr("inhouse.web.httpx.AsyncClient", lambda **k: real(transport=httpx.MockTransport(discord)))
            got = [(await c.get("/api/invite")).json() for _ in range(3)]
            monkeypatch.setattr("inhouse.web.httpx.AsyncClient", real)
        return got
    good = run(go(True))
    assert good[0] == good[2] == {"name": "Our <server>", "icon": "https://cdn.discordapp.com/icons/42/abc.webp?size=128", "about": "", "members": 9, "online": 3}
    assert len(asked) == 1  # kept, not asked for on every visit
    assert run(go(False))[0] == {"name": "our Discord", "icon": "", "about": "", "members": 0, "online": 0}


def test_staff_set_the_announcement_everyone_sees():
    async def go():
        app = create_app(Engine(), Bridge(), settings(), FakeDemo())
        staff, player, out = await signed_in(app, "1"), await signed_in(app, "2"), client(app)
        assert not (await out.get("/api/state")).json()["news"]["text"]  # nothing until staff write one
        assert (await player.post("/api/admin/news", json={"text": "hi"})).status_code == 403
        for bad in ("//evil.example", "https://evil.example", "/\\evil.example", "javascript:alert(1)"):
            assert (await staff.post("/api/admin/news", json={"text": "hi", "link": bad})).status_code == 422
        assert (await staff.post("/api/admin/news", json={"text": " New  season ", "link": "/lab#/live"})).status_code == 200
        assert (await out.get("/api/state")).json()["news"] == {"text": "New season", "link": "/lab#/live"}
        await staff.post("/api/admin/news", json={"text": "", "link": "/lab"})
        assert (await out.get("/api/state")).json()["news"] == {"text": "", "link": ""}
    run(go())


def test_history_filters_and_compare():
    async def go():
        e = Engine()
        for uid, name in Bridge.people.items():
            e.upsert_user(uid, name)
        q = e.create_queue("Q", {"team_size": 1, "ready_seconds": 0, "best_of": 1}, "1")
        for at, pair in ((1000, "12"), (2000, "13")):
            e.clock = lambda at=at: at
            for uid in pair:
                e.join(q, uid)
            e.set_result(e.active_match_of("1")["id"], 0, "1")
        c = await signed_in(create_app(e, Bridge(), settings(), FakeDemo()), "2")
        found = lambda s: c.get("/api/matches" + s)
        ids = lambda r: [m["id"] for m in r.json()["matches"]]
        assert ids(await found("")) == [2, 1] and ids(await found("?player=2")) == [1]
        assert ids(await found("?since=1500")) == [2] and ids(await found("?until=2000")) == [1]
        assert ids(await found("?queue=99")) == []
        assert ids(await found("?ids=1")) == [1] and ids(await found("?ids=2,1,x")) == [2, 1] and ids(await found("?ids=x")) == []
        vs = (await c.get("/api/compare/1/2")).json()
        assert vs["against"]["games"] == 1 and sum(vs["against"]["wins"]) == 1 and vs["together"]["games"] == 0
        assert (await c.get("/api/compare/1/1")).status_code == 409
    run(go())


def test_open_tabs_can_tell_the_website_changed(monkeypatch):
    async def go():
        c = client(create_app(Engine(), Bridge(), settings(), FakeDemo()))
        version = lambda: c.get("/api/state")
        first = (await version()).json()["version"]
        assert first and (await version()).json()["version"] == first
        load = assets.load
        monkeypatch.setattr(assets, "load", lambda name: (b"", "new") if name == "app.js" else load(name))
        assert (await version()).json()["version"] != first
    run(go())


def test_match_graph_is_public():
    async def go():
        e = Engine()
        for uid, name in Bridge.people.items():
            e.upsert_user(uid, name)
        q = e.create_queue("Q", {"team_size": 1, "ready_seconds": 0, "best_of": 1}, "1")
        for at, pair in ((1000, "12"), (2000, "13")):
            e.clock = lambda at=at: at
            for uid in pair:
                e.join(q, uid)
            mid = e.active_match_of("1")["id"]
            e.clock = lambda at=at: at + 600
            e.set_result(mid, 0, "1")
        app = create_app(e, Bridge(), settings(), FakeDemo())
        stranger, c = client(app), await signed_in(app, "2")
        seen = await stranger.get("/api/matches/graph")
        d = seen.json()
        assert [m["id"] for m in d["matches"]] == [1, 2] and d["players"] == 3 and d["queues"] == {str(q): "Q"}
        assert d["matches"][0]["minutes"] == 10 and d["matches"][0]["swing"] > 0 and d["matches"][0]["sigma"] == 167 and d["matches"][0]["team"] is None
        assert not any(name in seen.text for name in Bridge.people.values())  # nobody is named
        # The full history and looking up one person still need a sign-in.
        assert (await stranger.get("/api/matches")).status_code == 401
        assert (await stranger.get("/api/matches/graph?player=2")).status_code == 401
        assert (await stranger.get(f"/api/players/1/matches/{q}")).status_code == 401
        rows = (await c.get(f"/api/players/1/matches/{q}")).json()
        assert {k: v["vs"] for k, v in rows.items()} == {"1": ["2"], "2": ["3"]}
        assert all(v["with"] == [] and not v["mvp"] and v["stats"] is None for v in rows.values())
        mine = (await c.get("/api/matches/graph?player=2")).json()["matches"]
        won = mine[0]["team"] == mine[0]["winner"]
        assert len(mine) == 1 and (mine[0]["change"] > 0) == won
        assert [m["id"] for m in (await stranger.get("/api/matches/graph?since=2000")).json()["matches"]] == [2]
        assert e.match_graph(most=1)["more"] and [m["id"] for m in e.match_graph(most=1)["matches"]] == [2]
        e._run("UPDATE queues SET archived=1")
        assert (await stranger.get("/api/matches/graph")).json()["matches"] == []
        assert len((await c.get("/api/matches/graph")).json()["matches"]) == 2
    run(go())


def test_transcripts_and_export():
    async def go():
        e = Engine()
        for uid, name in (("1", "=cmd()"), ("2", "Player")):
            e.upsert_user(uid, name)
        q = e.create_queue("Q", {"team_size": 1, "ready_seconds": 0, "best_of": 1}, "1")
        e.join(q, 1)
        e.join(q, 2)
        e.set_result(1, 0, "1")
        app = create_app(e, Bridge(), settings(public_view=True), FakeDemo())
        stranger, c = client(app), await signed_in(app, "2")
        assert (await c.get("/api/matches/1/transcript")).status_code == 409  # nothing saved yet
        e.save_transcript(1, [{"text": "hi"}], {"5": ("image/png", b"x")})
        assert (await c.get("/api/matches/1/transcript")).json()["messages"] == [{"text": "hi"}]
        assert (await c.get("/api/matches/1")).json()["transcript"]
        image = await c.get("/api/matches/1/images/5")
        assert image.content == b"x" and image.headers["content-type"] == "image/png"
        assert image.headers["x-content-type-options"] == "nosniff"
        assert (await c.get("/api/matches/1/images/6")).status_code == 404
        assert (await stranger.get("/api/matches/export")).status_code == 401
        for path in ("transcript", "images/5"):  # private even with a public portal
            assert (await stranger.get(f"/api/matches/1/{path}")).status_code == 401
        sheet = (await c.get("/api/matches/export")).text
        assert sheet.count("\n") == 3 and ",'=cmd()," in sheet
    run(go())


def test_every_default_rank_has_a_picture():
    async def go():
        e = Engine()
        c = client(create_app(e, Bridge(), settings(), FakeDemo()))
        icons = {rank_icon(r["name"]) for r in e.ranks()}
        assert len(icons) == 6 and None not in icons and rank_icon("Wood") is None
        for icon in icons:
            r = await c.get(f"/static/ranks/{icon}.png")
            assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
        assert (await c.get("/static/ranks/nope.png")).status_code == 404
        for path, kind in (("/favicon.ico", "image/x-icon"), ("/static/favicon.png", "image/png"), ("/static/apple-touch-icon.png", "image/png")):
            r = await c.get(path)
            assert r.status_code == 200 and r.headers["content-type"].startswith(kind)
            assert path in (await c.get("/")).text
    run(go())


def test_browsers_keep_files_until_they_change(tmp_path, monkeypatch):
    async def go():
        c = client(create_app(Engine(), Bridge(), settings(), FakeDemo()))
        page = (await c.get("/")).text
        assert (await c.get("/")).headers["cache-control"] == "no-cache"
        for name in ("app.js", "style.css", "favicon.png"):
            at = re.search(rf'"(/static/{re.escape(name)}\?v=\w+)"', page)[1]
            assert "immutable" in (await c.get(at)).headers["cache-control"]
            old = await c.get(f"/static/{name}?v=old")  # a page from before an update still gets a working file
            assert old.status_code == 200 and old.headers["cache-control"] == "no-cache"
        script = (await c.get("/static/app.js")).text
        for part in assets.SCRIPTS:
            assert (assets.STATIC / "js" / f"{part}.js").read_bytes().decode() in script
        assert {p.stem for p in (assets.STATIC / "js").glob("*.js")} == set(assets.SCRIPTS)  # none left out
        shutil.copytree(assets.STATIC, tmp_path / "static")
        monkeypatch.setattr(assets, "STATIC", tmp_path / "static")
        with open(tmp_path / "static" / "js" / "core.js", "a") as f:
            f.write("\n// changed\n")
        assert (await c.get("/")).text != page  # an edit gets a new address
    run(go())


def test_staff_tools_preview_then_save():
    async def go():
        e = Engine()
        for u, n in Bridge.people.items():
            e.upsert_user(u, n)
        q = e.create_queue("Q", {"team_size": 1, "ready_seconds": 0, "best_of": 1}, "1")
        other = e.create_queue("Other", {"team_size": 1}, "1")
        c = await signed_in(create_app(e, Bridge(), settings(), FakeDemo()), "1")
        e.join(q, 1), e.join(q, 2), e.set_result(1, 0, "1")
        board = lambda x=q: {p["id"]: p["mmr"] for p in e.leaderboard(x)}
        before = board()
        seen = (await c.post("/api/admin/matches/1/result", json={"result": "team2", "preview": True})).json()
        assert seen["matches"] == 1 and len(seen["players"]) == 2 and board() == before
        swap = {"out": "2", "new": "3"}
        assert (await c.post("/api/admin/matches/1/replace", json={**swap, "preview": True})).json()["players"] and board() == before
        assert (await c.post("/api/admin/matches/1/replace", json=swap)).json() == {"ok": True} and set(board()) == {"1", "3"}
        edit = {"users": [], "stat": "mmr", "action": "add", "value": 10}
        plan = (await c.post(f"/api/admin/queues/{q}/stats", json={**edit, "preview": True})).json()["plan"]
        before = board()
        r = await c.post(f"/api/admin/queues/{q}/stats", json={**edit, "seen": {"1": plan[0]["before"] if plan[0]["id"] == "1" else plan[1]["before"]}})
        assert r.json() == {"skipped": ["Third"]}  # its numbers weren't the ones previewed
        assert board() == {"1": before["1"] + 10, "3": before["3"]}
        sheet = (await c.get(f"/api/admin/queues/{q}/sheet")).content.decode("utf-8")
        new = sheet.replace(f",{board()['1']},", ",1234,", 1)
        assert len((await c.post(f"/api/admin/queues/{q}/sheet", json={"text": new, "preview": True})).json()["plan"]) == 1
        assert (await c.post(f"/api/admin/queues/{q}/sheet", json={"text": new})).json() == {"skipped": []} and board()["1"] == 1234
        a, b = e.queue(q)["ladder"], e.queue(other)["ladder"]
        carry = {"source": a, "target": b, "how": "copy"}
        assert len((await c.post("/api/admin/transfer", json={**carry, "preview": True})).json()["plan"]) == 2 and not board(other)
        await c.post("/api/admin/transfer", json=carry)
        assert board(other) == board()
        assert (await c.post(f"/api/admin/queues/{other}/link", json={"name": "Q"})).json() == {"ok": True}
        assert e.queue(other)["ladder"] == a
        await c.post("/api/admin/serverwide", json={"name": "All"})
        assert (await c.get("/api/admin")).json()["serverwide"]
        assert (await c.get(f"/api/queues/{q}/calculate?blue=1000&orange=900")).json()["outcomes"]
        assert (await c.get(f"/api/queues/{q}/calculate?blue=x&orange=900")).status_code == 409
    run(go())


def test_docs_are_complete():
    async def go():
        import re
        from inhouse.web import DOCS, PAGES
        app = create_app(Engine(), Bridge(), settings(), FakeDemo())
        c = await signed_in(app, "1")
        names = [n for _, group in DOCS for n in group]
        assert sorted(names) == sorted(p.stem for p in PAGES.glob("*.md"))
        for n in names:
            r = (await c.get(f"/api/pages/{n}")).json()
            assert r["text"].startswith("# ") and len(r["menu"]) == len(DOCS)
            for link in re.findall(r"\]\(/docs/([^)]+)\)", r["text"]):
                assert link in names, link
        assert (await c.get("/api/pages/..%2Fsecret")).status_code == 404
    run(go())


def test_other_addresses_lead_to_the_main_one():
    async def go():
        app = create_app(Engine(), Bridge(), SimpleNamespace(**{**vars(settings()), "public_url": "https://6mans.com"}), FakeDemo())
        async def get(host, path):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=f"https://{host}") as c:
                return await c.get(path)
        for host in ("www.6mans.com", "6mans.fly.dev"):
            r = await get(host, "/leaderboard/1?season=2")
            assert r.status_code == 307 and r.headers["location"] == "https://6mans.com/leaderboard/1?season=2"
        assert (await get("www.6mans.com", "//evil.com/x")).headers["location"] .startswith("https://6mans.com/")
        assert (await get("6mans.com", "/")).status_code == 200
        assert (await get("172.16.0.1", "/healthz")).status_code == 200
        assert (await get("172.16.0.1", "/healthz")).json() == {"ok": True, "busy": False, "matches": 0, "replays": 0, "queued": 0}
        with replay.job():
            assert (await get("172.16.0.1", "/healthz")).json()["busy"]
        assert (await get("6mans.fly.dev", "/api/state")).status_code == 200  # people's own programs keep working
    run(go())


def test_a_restart_closes_live_pages_cleanly(caplog):
    import time

    import uvicorn

    from inhouse.__main__ import Server

    async def go():
        app = create_app(Engine(), Bridge(), settings(public_view=True))
        server = Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", log_config=None, timeout_graceful_shutdown=2))
        serving = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        ready = [asyncio.Event() for _ in range(3)]

        async def page(told):
            async with httpx.AsyncClient() as c, c.stream("GET", f"http://127.0.0.1:{port}/api/events") as r:
                assert r.status_code == 200
                async for _ in r.aiter_text():
                    told.set()
        pages = [asyncio.create_task(page(told)) for told in ready]
        await asyncio.wait_for(asyncio.gather(*(told.wait() for told in ready)), 5)
        began = time.monotonic()
        server.should_exit = True
        await asyncio.wait_for(asyncio.gather(serving, *pages), 5)  # a page that was cut off would raise here
        return time.monotonic() - began

    assert run(go()) < 1.5
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


def test_best_times_and_own_ranks():
    async def go():
        e = Engine()
        q = e.create_queue("Q", {"team_size": 1, "ready_seconds": 0, "placements": 0}, "1")
        for uid in ("1", "2"):
            e.upsert_user(uid, "P" + uid)
            e.join(q, uid)
        e.set_result(e.active_match_of("1")["id"], 0, "1")
        app = create_app(e, Bridge(), settings(), demo=FakeDemo())
        assert (await client(app).get("/api/times")).status_code == 401
        c = await signed_in(app, "1")
        times = (await c.get("/api/times")).json()
        assert [f[0] for f in times["fills"]] == [q] and times["queues"] == {str(q): "Q"}
        ranks = (await c.get("/api/state")).json()["me"]["ranks"]
        assert set(ranks) == {str(q)} and ranks[str(q)]["climb"]["mmr"] == ranks[str(q)]["mmr"]
        assert (await c.get("/api/admin/activity")).json()["fairness"]["reasons"] == []
    run(go())
