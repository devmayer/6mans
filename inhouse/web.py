"""Web portal: a small JSON API over Engine, plus the static page.

Every Discord server has its own pages and data. Addresses starting /api/s/SERVER_ID are for that server,
and plain /api ones are for the owner's server, as they were before there were others.
"""
import asyncio
import csv
import gzip
import hashlib
import io
import json
import logging
import re
import secrets
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlencode, urlparse, unquote
from weakref import WeakKeyDictionary

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, ValidationError, field_validator
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import ClientDisconnect

from . import assets, card, replay, support
from .engine import TEAMS, TIE, QueueError
from .here import Current, Unsure
from .lab import MOST_A_DAY

log = logging.getLogger("inhouse.web")

PAGES = Path(__file__).parent / "pages"  # open to everyone, so keep anything private out
RANK_PICTURES = {p.name for p in (assets.STATIC / "ranks").glob("*.png")}
TIER_PICTURES = {p.name for p in (assets.STATIC / "tiers").glob("*.png")}  # Rocket League's own ranks. Not in ranks/, because the bot uploads those as emoji
MODE_PICTURES = {p.name for p in (assets.STATIC / "modes").glob("*.png")}
GUIDE_PICTURES = {f.name for f in (assets.STATIC / "guide").glob("*.webp")}
DISCORD = "https://discord.com/api/v10"
ASKED = ContextVar("asked")  # the (engine, bridge) of the server a request is about


class VoteIn(BaseModel):
    kind: str
    choice: str


class UserIn(BaseModel):
    user_id: str


class QueueIn(BaseModel):
    name: str
    config: dict
    channel_id: str = ""


class RanksIn(BaseModel):
    ranks: list[dict]


class BanIn(BaseModel):
    user_id: str
    minutes: int
    reason: str = ""


class RatingIn(BaseModel):
    user_id: str
    mmr: int


class ResultIn(BaseModel):
    result: str
    preview: bool = False


class SubIn(BaseModel):
    out: str
    new: str


class ReplaceIn(BaseModel):
    out: str
    new: str
    preview: bool = False


class StatsIn(BaseModel):
    users: list[str]  # empty means everyone on the leaderboard
    stat: str
    action: str
    value: float = 0
    preview: bool = False
    seen: dict[str, dict[str, int]] = {}  # each player's stats when the change was previewed


class SheetIn(BaseModel):
    text: str
    preview: bool = False


class TypedIn(BaseModel):
    """One game a player types in by hand."""
    size: int = Field(ge=1, le=4)
    us: int = Field(ge=0, le=99)
    them: int = Field(ge=0, le=99)
    goals: int = Field(ge=0, le=99)
    assists: int = Field(ge=0, le=99)
    saves: int = Field(ge=0, le=99)
    shots: int = Field(ge=0, le=99)


class NewsIn(BaseModel):
    text: str = Field("", max_length=90)
    link: str = Field("", max_length=200, pattern=r"^(/([\w#?=&%.-][\w/#?=&%.-]*)?)?$")  # a page of this site


class LinkIn(BaseModel):
    name: str = ""


class BallIn(BaseModel):
    match: Annotated[str, Field(pattern=r"^[0-9A-Fa-f]{32}$")]
    id: Annotated[str, Field(pattern=r"^[0-9a-fA-F-]{36}$")]


class ShareIn(BaseModel):
    how: Literal["me", "unlisted", "public"]


Match = Annotated[str, Field(pattern=r"^[0-9A-F]{32}$")]
Rank = tuple[Annotated[int, Field(ge=0, le=22)], Annotated[int, Field(ge=0, le=3)], Annotated[int, Field(ge=-1000, le=5000)]]


class MatchRanksIn(BaseModel):
    """Everyone's rank in ranked matches: {match: {fingerprint: (their ID here if nobody knows them, rank before, rank after, whether it's the sender)}}."""
    games: dict[Match, dict[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")], tuple[Annotated[str, Field(pattern=r"^[0-9a-f]{12}$")], Rank | None, Rank, bool]]] = Field(max_length=20)

    @field_validator("games")
    @classmethod
    def small(cls, games):
        if any(len(p) > 8 or sum(x[3] for x in p.values()) > 1 for p in games.values()):
            raise ValueError("A match has at most 8 players, and one of them is you")
        return games


class RealIn(BaseModel):
    """Tier 0 to 22, division 0 to 3, MMR, and when it was seen."""
    ranks: dict[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")],
                dict[Literal["1", "2", "3"], tuple[Annotated[int, Field(ge=0, le=22)], Annotated[int, Field(ge=0, le=3)],
                                                   Annotated[int, Field(ge=-1000, le=5000)], Annotated[int, Field(ge=0, le=9999999999)]]]] = Field(max_length=5000)
    # What single matches did to a rank: {account: {match: (team size, before, after)}}, each rank as tier, division and MMR.
    games: dict[Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")], dict[Match, tuple[Literal["1", "2", "3"], Rank | None, Rank]]] = Field({}, max_length=5000)
    ball: dict[Match, Annotated[str, Field(pattern=r"^[0-9a-fA-F-]{36}$")]] = Field({}, max_length=20000)   # where a match is on ballchasing


class OptIn(BaseModel):
    on: bool


class CarryIn(BaseModel):
    source: int
    target: int
    how: str
    blend: str = "average"
    preview: bool = False


# The docs, in menu order. Each is a file in pages/ whose first line is its title.
DOCS = [("Getting started", ["guide", "faq", "commands"]),
        ("The Windows app", ["app-guide", "app-live-stats", "app-replays", "app-help"]),
        ("Playing", ["matches", "report-cards", "scoreboards", "leaderboards", "parties"]),
        ("MMR", ["mmr", "ranks-and-roles"]),
        ("For staff", ["setup", "corrections", "stats-linking", "penalties"]),
        ("More", ["changelog", "privacy"])]
EXAMPLES = {f.name[:-3].replace("_", "/"): f for f in (Path(__file__).parent / "lab" / "example").glob("*.gz")}
VISIT = 1800  # seconds away before opening the site counts as a new visit
visit_log = logging.getLogger("inhouse.visits")
LISTEN = 25  # seconds the app's question about queues may stay open
APP_PAUSED = True  # turns the Replay Copilot download off, such as while a new version is being finished. PAUSED in static/getcoach.js goes with it
APP_FILE = Path(__file__).parent / "lab" / "6mans-coach.exe"  # the app's own repository builds it
NEWS = {"text": "", "link": ""}  # the announcement until staff write one: none
INVITE = "uTEURSVzKZ"  # the Discord invite shown on every page. core.js and the Replay Copilot page link to it too
EPIC_PAUSED = ""  # a reason here turns off "Pick from your recent matches" in every copy of the app, such as when players get warnings
EVERYONE = "everyone"  # for the Replay Copilot beta, in place of a role
WAIT = {"error": "The bot is starting up. Try again in a moment."}
RESULTS = {"team1": 0, "team2": 1, "tie": TIE, "cancel": None}


class PickServer:
    """Works out which server a request is about, before anything else sees it."""

    def __init__(self, app, main, find, ready):
        self.app, self.main, self.find, self.ready = app, main, find, ready

    async def __call__(self, scope, receive, send):
        picked = self.main
        if scope["type"] == "http" and (m := re.match(r"/api/s/([^/]*)(/.*|$)", scope["path"])):
            server = self.find(m[1])
            if not server and not self.ready():
                return await JSONResponse(WAIT, 503)(scope, receive, send)
            if not server:
                return await JSONResponse({"error": "That server doesn't use this bot."}, 404)(scope, receive, send)
            picked = server.engine, getattr(server, "bridge", server)
            scope = {**scope, "path": "/api" + m[2], "raw_path": ("/api" + m[2]).encode()}
        before = ASKED.set(picked)
        try:
            await self.app(scope, receive, send)
        finally:
            ASKED.reset(before)


def create_app(main_engine, main_bridge, settings, demo=None, servers=None, box=None, lab=None, desk=None) -> FastAPI:
    """A bridge answers questions about Discord: member(id), channels(), voice_channels(), roles().

    servers finds the other servers: find(id) and a dict called servers.
    box is the log on disk. desk sends the contact form to the owner.
    """
    app = FastAPI(title=settings.app_name, docs_url=None, redoc_url=None, openapi_url=None)
    engine, bridge = Current(lambda: ASKED.get()[0]), Current(lambda: ASKED.get()[1])
    find = servers.find if servers else lambda _: None
    streams: WeakKeyDictionary = WeakKeyDictionary()  # engine -> pages waiting to hear about its changes
    closing = asyncio.Event()  # the site is shutting down

    def hang_up():
        """End every open page's live connection, so a restart doesn't have to cut them off. Pages reconnect by themselves."""
        closing.set()
        for waiting in list(streams.values()):
            for event in list(waiting):
                event.set()

    app.state.hang_up = hang_up
    cards: dict[tuple, bytes] = {}

    def watchers(of):
        if of not in streams:
            waiting = streams[of] = set()
            of.listeners.append(lambda *_: [event.set() for event in waiting])
        return streams[of]

    def about():
        """The server a request is about, for the page's header."""
        return bridge.about() if servers else {"id": "", "name": settings.app_name, "home": True, "icon": "", "members": 0}

    @app.exception_handler(QueueError)
    async def rule_broken(_, exc):
        return JSONResponse({"error": str(exc)}, 409)

    @app.exception_handler(Unsure)
    async def unsure(_, exc):
        return JSONResponse(WAIT, 503)

    @app.exception_handler(HTTPException)
    async def http_error(_, exc):
        return JSONResponse({"error": exc.detail}, exc.status_code, headers=exc.headers)

    home = urlparse(settings.public_url)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # Send people from www and older addresses to the main one, since a sign-in only works where it began.
        if home.scheme == "https" and request.url.hostname != home.hostname and request.method in ("GET", "HEAD") \
                and not request.url.path.startswith(("/api/", "/healthz")):
            query = f"?{request.url.query}" if request.url.query else ""
            return RedirectResponse(f"https://{home.netloc}/{request.url.path.lstrip('/')}{query}", 307)
        # Browsers can't add this header from another site, which stops forged requests.
        if request.method not in ("GET", "HEAD") and request.headers.get("x-portal") != "1":
            return JSONResponse({"error": "Bad request"}, 400)
        began = time.monotonic()
        response = await call_next(request)
        took, path = time.monotonic() - began, request.url.path
        if request.method not in ("GET", "HEAD") and path.startswith("/api/"):
            uid = request.session.get("uid")
            log.info("Website: %s sent %s %s, answered %s", engine.user_view(uid)["name"] if uid else "someone signed out",
                     request.method, path, response.status_code)
        elif response.status_code >= 500 and response.status_code != 503:
            log.warning("Website: %s answered %s", path, response.status_code)
        if took > 3 and path != "/api/lab/app/waiting":  # the app holds this one open on purpose
            log.warning("Website: %s took %.1f seconds", path, took)
        person = f"script-src 'self' {support.CLOUDFLARE}; frame-src {support.CLOUDFLARE}; " if support.captcha() else ""
        response.headers["Content-Security-Policy"] = (
            f"default-src 'self'; {person}img-src 'self' https://cdn.discordapp.com data: http://127.0.0.1:8713; "  # the coach app's icon, to see if it's running
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if not request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    app.add_middleware(SessionMiddleware, secret_key=settings.secret, same_site="lax", max_age=14 * 86400,
                       https_only=settings.public_url.startswith("https://"), session_cookie="portal")
    app.add_middleware(PickServer, main=(main_engine, main_bridge), find=find,
                       ready=lambda: not servers or servers.is_ready())  # last added runs first

    # ---------- who is asking ----------
    async def current(request):
        uid = request.session.get("uid")
        member = await bridge.member(uid) if uid else None
        if not member:
            return None
        if engine.user_view(uid) != {"id": uid, "name": member["name"], "avatar": member["avatar"]}:
            engine.upsert_user(uid, member["name"], member["avatar"])
        return {"id": uid, **member}

    async def viewer(request):
        user = await current(request)
        if not user and not settings.public_view:
            raise HTTPException(401, "Sign in to see this.")
        return user

    async def player(request):
        user = await current(request)
        if not user:
            raise HTTPException(401, "Sign in first.")
        return user["id"]

    async def staff(request):
        user = await current(request)
        if not user or not user["staff"]:
            raise HTTPException(403, "Only staff can do that.")
        return user["id"]

    async def known(uid):
        """Make sure a player picked by staff exists here, looking them up in Discord if needed."""
        uid = uid.strip()
        member = await bridge.member(uid) if uid.isdigit() else None
        if member:
            engine.upsert_user(uid, member["name"], member["avatar"])
        return uid

    # ---------- signing in ----------
    @app.get("/auth/login")
    async def login(request: Request, server: str = "", match: int = 0, lab: bool = False):
        if demo:
            return RedirectResponse("/lab" if lab else "/")
        request.session["back"] = server if find(server) else ""
        request.session["match"] = match  # the match they wanted to open
        request.session["lab"] = lab
        state = secrets.token_urlsafe(24)
        request.session["state"] = state
        return RedirectResponse("https://discord.com/oauth2/authorize?" + urlencode({
            "client_id": settings.client_id, "response_type": "code", "scope": "identify guilds", "state": state,
            "redirect_uri": settings.public_url + "/auth/callback", "prompt": "none"}))

    @app.get("/auth/callback")
    async def callback(request: Request, code: str = "", state: str = ""):
        expected, back, match = request.session.pop("state", None), request.session.pop("back", ""), request.session.pop("match", 0)
        lab = request.session.pop("lab", False)
        if demo or not code or not expected or not secrets.compare_digest(state.encode(), expected.encode()):
            return RedirectResponse("/?signin=failed")
        try:
            async with httpx.AsyncClient(timeout=15) as http:
                token = await http.post(DISCORD + "/oauth2/token", data={
                    "grant_type": "authorization_code", "code": code,
                    "redirect_uri": settings.public_url + "/auth/callback",
                    "client_id": settings.client_id, "client_secret": settings.client_secret})
                token.raise_for_status()
                key = {"Authorization": "Bearer " + token.json()["access_token"]}
                me = await http.get(DISCORD + "/users/@me", headers=key)
                me.raise_for_status()
                theirs = await http.get(DISCORD + "/users/@me/guilds", headers=key)
                theirs.raise_for_status()
            uid = me.json()["id"]
            shared = [g["id"] for g in theirs.json() if find(g["id"])]
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            log.warning("Discord sign-in failed: %s", exc)
            return RedirectResponse("/?signin=failed")
        request.session.clear()
        request.session.update(uid=uid)
        visits[uid] = time.time()
        visit_log.info("%s (%s) signed in with Discord", " ".join(str(me.json().get("global_name") or me.json().get("username") or "?").split())[:40], uid)
        to = "/lab" if lab else f"/match/{match}" if match else ""
        if back in shared:
            return RedirectResponse(f"/s/{back}{to}")
        return RedirectResponse(to or "/")

    @app.post("/auth/logout")
    async def logout(request: Request):
        request.session.clear()
        return {"ok": True}

    # ---------- reading ----------
    seen_invite = {"at": 0.0, "card": {"name": "our Discord", "icon": "", "about": "", "members": 0, "online": 0}}

    @app.get("/api/invite")
    async def invite_card():
        """What Discord itself shows for the invite: name, picture and how many are on. Asked for every 10 minutes at most."""
        if time.time() - seen_invite["at"] > 600:
            seen_invite["at"] = time.time()
            try:
                async with httpx.AsyncClient(timeout=5) as http:
                    r = await http.get(f"https://discord.com/api/v10/invites/{INVITE}", params={"with_counts": "true"})
                r.raise_for_status()
                d, g = r.json(), r.json()["guild"]
                icon = f"https://cdn.discordapp.com/icons/{int(g['id'])}/{g['icon']}.webp?size=128" if re.fullmatch(r"\w+", g.get("icon") or "") else ""
                seen_invite["card"] = {"name": str(g["name"]), "icon": icon, "about": str(g.get("description") or ""),
                                       "members": int(d.get("approximate_member_count") or 0), "online": int(d.get("approximate_presence_count") or 0)}
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
                log.warning("Couldn't read the Discord invite: %s", type(e).__name__)  # the last card, or a plain one, still links there
        return seen_invite["card"]

    visits = {}  # user: when they last had the site open, so a refresh isn't a new visit

    def came_back(user):
        now, was = time.time(), visits.get(user["id"], 0)
        visits[user["id"]] = now
        if now - was > VISIT and not demo:
            visit_log.info("%s (%s) opened the site, already signed in", " ".join(user["name"].split())[:40], user["id"])
        if len(visits) > 5000:
            for uid in [u for u, t in visits.items() if now - t > VISIT]:
                del visits[uid]

    @app.get("/api/state")
    async def state(request: Request):
        user = await current(request)
        out = {"app": settings.app_name, "demo": bool(demo), "now": time.time(), "me": None, "locked": False,
               "server": about(), "version": assets.version(), "signed_in": bool(request.session.get("uid")),
               "captcha": "" if request.session.get("uid") else support.captcha()}
        if about()["home"]:
            out["news"] = engine.get_meta("news", NEWS)
        if demo:
            out["demo_users"] = demo.logins()
        if user:
            came_back(user)
            row = engine.user(user["id"])
            match = engine.active_match_of(user["id"])
            out["me"] = {"id": user["id"], "name": user["name"], "avatar": user["avatar"], "staff": user["staff"], "lab": in_lab(user), "lab_see": may_lab(user),
                         "banned_until": row["banned_until"], "ban_reason": row["ban_reason"],
                         "match": engine.match_view(match) if match else None,
                         "party": [engine.user_view(u) for u in engine.party(user["id"])], "ranks": engine.own_ranks(user["id"])}
        elif not settings.public_view:
            out["locked"] = True
            out["lab_out"] = bool(lab and about()["home"] and engine.get_meta("lab_role"))   # staff only: the front page keeps quiet about it
            out["boards"] = [{"id": q["id"], "name": q["name"]} for q in engine.queues()]
            # Enough for the banner about matches being played, without who's in them.
            out["playing"] = [{k: m[k] for k in ("id", "queue", "phase", "created_at", "live_at")}
                              for m in map(engine.match_view, engine.active_matches())]
            return out
        if user and lab and about()["home"]:
            out["real"] = lab.real(about()["id"])   # Rocket League ranks, where known
        out["queues"] = [engine.queue_view(q) for q in engine.queues()]
        out["active"] = [engine.match_view(m) for m in engine.active_matches()]
        out["recent"] = [engine.match_view(m) for m in engine.history(limit=6)]
        return out

    @app.get("/api/waiting")
    async def waiting_now(request: Request):
        """What Replay Copilot's menu shows about 6mans: how full the queues are, and the viewer's own match."""
        return now_waiting(await player(request))

    def now_waiting(uid):
        m = engine.active_match_of(uid)
        queues = [(q["id"], q["name"], json.loads(q["config"])["team_size"] * 2, [e["user_id"] for e in engine.entries(q["id"])]) for q in engine.queues()]
        return {"now": time.time(), "queues": [{"id": i, "name": name, "size": size, "n": len(who), "mine": uid in who} for i, name, size, who in queues],
                "match": m and {"id": m["id"], "phase": m["phase"], "deadline": engine.match_view(m)["deadline"], "since": engine.match_view(m)["live_at"],
                                "ready": any(p["user_id"] == uid and p["ready"] for p in engine.players(m["id"]))}}

    @app.get("/api/events")
    async def events(request: Request):
        await viewer(request)
        event, waiting = asyncio.Event(), watchers(ASKED.get()[0])
        waiting.add(event)

        async def stream():
            try:
                yield "data: hello\n\n"
                while not closing.is_set():
                    try:
                        await asyncio.wait_for(event.wait(), 20)
                        if closing.is_set():
                            return
                        event.clear()
                        yield "data: changed\n\n"
                        await asyncio.sleep(0.15)  # group bursts of changes together
                    except TimeoutError:
                        yield ": still here\n\n"
            finally:
                waiting.discard(event)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    @app.get("/api/matches")
    async def matches(request: Request, queue: int = 0, page: int = 0, player: str = "",
                      since: float = 0, until: float = 0, ids: str = ""):
        await viewer(request)
        only = [int(x) for x in ids[:2000].split(",") if x.isascii() and x.isdigit() and len(x) < 16] if ids else None
        rows = engine.history(qid=queue or None, uid=player or None, since=since, until=until, ids=only,
                              limit=21, offset=max(0, min(page, 100000)) * 20)
        return {"matches": [engine.match_view(m) for m in rows[:20]], "more": len(rows) > 20}

    @app.get("/api/matches/graph")
    async def match_graph(request: Request, queue: int = 0, player: str = "", since: float = 0, until: float = 0):
        # Open to everyone, like leaderboards. Only members can look up one person or an archived queue.
        inside = settings.public_view or bool(await current(request))
        if player and not inside:
            raise HTTPException(401, "Sign in to see this.")
        return engine.match_graph(queue or None, player or None, since, until, archived=inside)

    @app.get("/api/times")
    async def times(request: Request):
        """When queues have filled up lately, for the best times grid."""
        await viewer(request)
        return engine.fills()

    @app.get("/api/matches/export")
    async def export(request: Request, queue: int = 0, player: str = "", since: float = 0, until: float = 0):
        if not await current(request):
            raise HTTPException(401, "Sign in to download this.")
        out = io.StringIO()
        sheet = csv.writer(out)
        sheet.writerow(["Match", "Queue", "Finished (UTC)", "Result", "MMR counted", "Player", "Player ID", "Team",
                        "MMR before", "MMR after", "Change"])
        for m in engine.history(qid=queue or None, uid=player or None, since=since, until=until, limit=5000):
            v = engine.match_view(m)
            result = "Tie" if v["winner"] == TIE else TEAMS[v["winner"]]
            when = time.strftime("%Y-%m-%d %H:%M", time.gmtime(v["finished_at"]))
            for p in v["players"]:
                # A leading quote stops spreadsheets running a name that starts like a formula.
                safe = [("'" + s if s[:1] in "=+-@\t\r" else s) for s in (v["queue"], p["name"])]
                sheet.writerow([v["id"], safe[0], when, result, "yes" if v["ranked"] else "no", safe[1],
                                f'="{p["id"]}"', TEAMS[p["team"]], p["mmr"] if v["ranked"] else "", p["after"], p["delta"]])
        return Response("\ufeff" + out.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="match_history.csv"'})

    # Match chat is only for members of the server, even when the rest of the portal is public.
    @app.get("/api/matches/{mid}/transcript")
    async def transcript(request: Request, mid: int):
        await player(request)
        return {"match": engine.match_view(engine.match(mid)), "messages": engine.transcript(mid)}

    @app.get("/api/matches/{mid}/images/{ident}")
    async def transcript_image(request: Request, mid: int, ident: str):
        await player(request)
        row = engine.transcript_image(mid, ident)
        if not row:
            raise HTTPException(404, "Not found")
        return Response(row["data"], media_type=row["type"], headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/api/matches/{mid}/card.png")
    async def report_card(request: Request, mid: int):
        await viewer(request)
        m = engine.match_view(engine.match(mid))
        if not m["card"]:
            raise HTTPException(404, "That match has no report card yet.")
        site, where = urlparse(settings.public_url).netloc, about()["name"]
        key = about()["id"], mid, m["card"]
        if key not in cards:
            while len(cards) >= 8:  # they're about 200 KB each
                cards.pop(next(iter(cards)))
            cards[key] = await asyncio.to_thread(card.draw, m, where, site)
        return Response(cards[key], media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})

    def only_3d(mid, reading):
        """Whether this game already counts for this match but isn't in Replay Copilot yet. Its copy is then only for Replay Copilot, and no result changes."""
        guid = (reading.get("picture") or "").removeprefix("replay:")
        found = lab and about()["home"] and not lab.has(about()["id"], guid) and lab.match_of(engine, guid)
        return bool(found) and found["id"] == mid

    @contextmanager
    def tell_failed(who):
        """Tells the copilot-log channel when an upload goes wrong. `who` is empty for a game they aren't sharing."""
        news = lab and about()["home"] and lab.news
        try:
            yield
        except (HTTPException, ClientDisconnect):
            raise
        except QueueError as why:
            if news and "already counted" not in str(why):
                news.failed(str(why), who)
            raise
        except Exception as why:
            if news:
                news.failed(f"Something broke on the site ({type(why).__name__}). The log has the details.", who)
            raise

    def tell_added(got, who, share="me", guid=""):
        """Tells it about a new replay. Ones that were here already aren't news."""
        news = lab and about()["home"] and lab.news
        if not news or "who" in got or got.get("again"):
            return
        score = f"{got['score'][0]} - {got['score'][1]}"
        if not got.get("own"):
            news.added(who, f"a game to {got['match']}, Blue {score} Orange", f"/match/{got['id']}", guid)
        elif share == "public":
            news.added(who, f"a public game, Blue {score} Orange", f"/lab#/replay/{guid}", guid)
        else:
            news.added_hidden()

    @app.post("/api/matches/{mid}/replays")
    async def add_replay(request: Request, mid: int):
        """One replay, as the request's body."""
        uid = await player(request)
        is_staff = (await current(request))["staff"]
        m, data = engine.can_replay(mid, uid, is_staff), bytearray()
        who = engine.user_view(uid)["name"]
        with tell_failed(who), replay.job():
            async for part in request.stream():
                data += part
                if len(data) > replay.BIGGEST:
                    raise QueueError("That file is too big to be a replay.")
            reading = await asyncio.to_thread(replay.read, bytes(data), engine.match_view(m)["players"], about()["home"])
        if only_3d(mid, reading):
            return {"winner": reading["winner"], "score": reading["score"], "again": True}
        with tell_failed(who):
            if engine.add_replay(mid, uid, reading, is_staff) == "ask":
                raise QueueError(f"I recognised {reading['fits']} of {len(engine.players(mid))} players, or the game ended early. "
                                 "Post it in the match's Discord channel instead, so the players can confirm it.")
        tell_added({"id": mid, "match": f"match #{mid}", "score": reading["score"]}, who)
        return {"winner": reading["winner"], "score": reading["score"]}

    @app.get("/api/matches/{mid}")
    async def match(request: Request, mid: int):
        await viewer(request)
        return engine.match_view(engine.match(mid))

    @app.get("/api/matches/{mid}/players")
    async def match_players(request: Request, mid: int):
        """What the player cards on a match page show."""
        await viewer(request)
        return engine.player_cards(engine.match(mid))

    # ---------- Replay Copilot: a beta in the bot's home server. Staff decide who may join, and each person opts in ----------
    def may_lab(user):
        role = engine.get_meta("lab_role")
        return bool(lab and user and about()["home"] and (user["staff"] or role == EVERYONE or role in user.get("roles", [])))

    def in_lab(user):
        return may_lab(user) and lab.joined(about()["id"], user["id"])

    async def lab_user(request):
        """Checked on every request, so taking the role away shuts the door within a minute."""
        if not about()["home"]:
            raise HTTPException(404, "Not found")
        user = await current(request)
        if not user:
            raise HTTPException(401, "Sign in first.")
        if not in_lab(user):
            raise HTTPException(403, "Join the Replay Copilot beta first." if may_lab(user) else "Replay Copilot isn't open to you.")
        return user

    if lab:
        async def zipped(found, request=None):
            """Sends a game, or a function that makes JSON, gzipped. X-Size is what it unpacks to, for the page's loading bar."""
            if found is None:
                raise HTTPException(404, "That game isn't here. It may have been taken back, or it's too old.")
            body = found if isinstance(found, bytes) else await asyncio.to_thread(lambda: gzip.compress(found().encode(), 4))
            size, tag = int.from_bytes(body[-4:], "little"), f'"{hashlib.sha256(body).hexdigest()[:20]}"'
            if request and tag in request.headers.get("if-none-match", ""):  # they've opened this game before
                return Response(status_code=304, headers={"ETag": tag, "Cache-Control": "private, no-cache"})
            return Response(body, media_type="application/octet-stream" if isinstance(found, bytes) else "application/json",
                            headers={"Content-Encoding": "gzip", "X-Size": str(size), "ETag": tag, "Cache-Control": "private, no-cache"})

        def asked():
            """The server's ID and its engine."""
            return about()["id"], engine

        async def onlooker(request):
            """Anyone signed in may look at the example games. Nothing behind this touches lab.db, so no real game can slip out."""
            if not about()["home"]:
                raise HTTPException(404, "Not found")
            user = await current(request)
            if not user:
                raise HTTPException(401, "Sign in first.")
            return user

        @app.get("/api/lab-example/status")
        async def example_status(request: Request):
            user = await onlooker(request)
            return {"count": 0, "failed": 0, "busy": False, "done": 0, "total": 0, "live": None, **{k: user[k] for k in ("id", "name", "avatar", "staff")}}

        @app.get("/api/lab-example/{name:path}")
        async def example(request: Request, name: str):
            """Replay Copilot's answers for made-up players, written by example.py."""
            await onlooker(request)
            found = EXAMPLES.get(name)
            return await zipped(found.read_bytes() if found else None, request)

        @app.post("/api/lab-example/{name:path}")
        async def example_save(request: Request, name: str):
            await onlooker(request)
            raise HTTPException(403, "These are example games, so nothing is saved.")

        @app.get("/api/lab/beta")
        async def lab_beta(request: Request):
            """Whether this person may join, and whether they have."""
            if not about()["home"]:
                raise HTTPException(404, "Not found")
            user = await current(request)
            if not user:
                raise HTTPException(401, "Sign in first.")
            return {"open": may_lab(user), "on": in_lab(user)}

        @app.post("/api/lab/beta")
        async def lab_opt(request: Request, body: OptIn):
            if not about()["home"]:
                raise HTTPException(404, "Not found")
            user = await current(request)
            if not user:
                raise HTTPException(401, "Sign in first.")
            if body.on and not may_lab(user):
                raise HTTPException(403, "Replay Copilot isn't open to you.")
            lab.join(about()["id"], user["id"], body.on)
            return {"on": body.on}

        @app.get("/api/lab/status")
        async def lab_status(request: Request):
            user = await lab_user(request)
            uid, (ident, _) = user["id"], asked()
            n = lab.db.execute("SELECT (SELECT COUNT(*) FROM lines WHERE server=?1 AND user_id=?2) + (SELECT COUNT(*) FROM own WHERE server=?1 AND user_id=?2)", (ident, uid)).fetchone()[0]
            return {"count": n, "failed": 0, "busy": bool(lab.reading and lab.reading[0] == ident), "done": 0, "total": 0, "live": None,
                    **{k: user[k] for k in ("id", "name", "avatar", "staff")}}

        @app.get("/api/lab/library")
        async def lab_library(request: Request):
            user = await lab_user(request)
            return await zipped(lab.library(*asked(), user))

        @app.get("/api/lab/heat")
        async def lab_heat(request: Request):
            user = await lab_user(request)
            wanted, fetch, work, keep = lab.driving(*asked(), user)
            games, todo = await asyncio.to_thread(wanted)
            answer, new = await asyncio.to_thread(work, games, fetch(todo))
            keep(new)
            return answer

        @app.get("/api/lab/ball/{guid}")
        async def lab_ball(request: Request, guid: str):
            """Where a match is on ballchasing, for anyone who can open it here."""
            user = await lab_user(request)
            return {"id": lab.ball(about()["id"], guid) if lab.game(*asked(), guid, "summary", user["id"]) else None}

        @app.get("/api/lab/board")
        async def lab_board(request: Request):
            await lab_user(request)
            return await zipped(lab.board(*asked()))

        @app.get("/api/lab/ranked")
        async def lab_ranked(request: Request):
            await lab_user(request)
            return await zipped(lab.ranked(*asked()))

        @app.get("/api/lab/mmr/{uid}")
        async def lab_mmr(request: Request, uid: str):
            user = await lab_user(request)
            return lab.climbs(about()["id"], uid, user["id"])

        @app.get("/api/lab/groups")
        async def lab_groups(request: Request):
            await lab_user(request)
            return lab.series(*asked())

        @app.get("/api/lab/group/{mid}")
        async def lab_group(request: Request, mid: int):
            await lab_user(request)
            return await zipped(lab.one_series(*asked(), mid))

        @app.get("/api/lab/match/{mid}")
        async def lab_match(request: Request, mid: int):
            await lab_user(request)
            return lab.watchable(*asked(), mid)

        @app.get("/api/lab/replay/{guid}")
        async def lab_game(request: Request, guid: str):
            user = await lab_user(request)
            return await zipped(lab.game(*asked(), guid, "summary", user["id"]), request)

        @app.get("/api/lab/replay/{guid}/frames")
        async def lab_frames(request: Request, guid: str):
            user = await lab_user(request)
            return await zipped(lab.game(*asked(), guid, "frames", user["id"]), request)

        @app.get("/api/lab/made")
        async def lab_made(request: Request):
            await lab_user(request)
            return lab.made()

        @app.get("/api/lab/open")
        async def lab_open(request: Request):
            """Your matches that still take replays."""
            return engine.awaiting_replays((await lab_user(request))["id"])

        @app.get("/api/lab/typed")
        async def lab_typed(request: Request):
            user = await lab_user(request)
            return lab.typed(about()["id"], user["id"])

        @app.post("/api/lab/typed")
        async def lab_type_in(request: Request, body: TypedIn):
            user = await lab_user(request)
            if body.us == body.them:
                raise HTTPException(400, "One team has to win. Check the score.")
            if body.goals + body.assists > body.us:
                raise HTTPException(400, "Your goals and assists add up to more than your team scored.")
            lab.type_in(about()["id"], user["id"], body.model_dump())
            return lab.typed(about()["id"], user["id"])

        @app.post("/api/lab/typed/{game}/remove")
        async def lab_untype(request: Request, game: int):
            user = await lab_user(request)
            lab.untype(about()["id"], user["id"], game)
            return lab.typed(about()["id"], user["id"])

        @app.get("/api/lab/app")
        async def lab_app(request: Request):
            key = about()["id"], (await lab_user(request))["id"]
            step = lab.app_linked(*key)
            return {"linked": bool(step), "step": step, "how": lab.app_share(*key)}

        @app.post("/api/lab/app/share")
        async def lab_app_share(request: Request, body: ShareIn):
            """Who can see the other games the app sends from now on, picked on the site."""
            return {"how": lab.app_share(about()["id"], (await lab_user(request))["id"], body.how)}

        @app.post("/api/lab/app")
        async def lab_app_key(request: Request):
            """A key that lets the coach app send this player's replays, and nothing else."""
            return {"key": lab.app_key(about()["id"], (await lab_user(request))["id"])}

        @app.post("/api/lab/app/forget")
        async def lab_app_forget(request: Request):
            lab.app_forget(about()["id"], (await lab_user(request))["id"])
            return {"linked": False}

        async def ranks_user(request):
            """The staff PC that sends ranks. Its key does nothing else, and stops working when its owner leaves staff."""
            if not about()["home"]:
                raise HTTPException(404, "Not found")
            uid = lab.app_user(f"{about()['id']}:ranks", request.headers.get("authorization", "").removeprefix("Bearer "))
            member = uid and await bridge.member(uid)
            if not member or not member["staff"]:
                raise HTTPException(401, "This PC isn't connected any more. Connect it again on the Staff page.")
            return {"id": uid, **member}

        @app.get("/api/lab/app/ranks")
        async def lab_marks(request: Request):
            user = await ranks_user(request)
            return {"name": user["name"], "marks": lab.marks(about()["id"]), "games": lab.places(about()["id"], user["id"])}

        @app.post("/api/lab/app/ranks")
        async def lab_ranks(request: Request, body: RealIn):
            await ranks_user(request)
            lab.set_real_games(about()["id"], body.games)
            lab.set_ball(about()["id"], body.ball)
            return {"kept": lab.set_real(about()["id"], body.ranks)}

        @app.post("/api/lab/app/matchranks")
        async def lab_match_ranks(request: Request, body: MatchRanksIn):
            """From the app, next to a ranked replay. Opens to whoever can open the match."""
            user = await app_user(request)
            return {"kept": lab.set_match_ranks(about()["id"], user["id"], body.games)}

        @app.get("/api/lab/ranks/{guid}")
        async def lab_ranks_of(request: Request, guid: str):
            user = await lab_user(request)
            guid = guid.upper()
            return lab.match_ranks(about()["id"], guid) if lab.game(*asked(), guid, "summary", user["id"]) else {}

        @app.get("/api/lab/ranks")
        async def lab_real(request: Request):
            await lab_user(request)
            return lab.real(about()["id"])

        async def app_user(request):
            """Who the coach app's key belongs to. They need the same access as on the site."""
            if not about()["home"]:
                raise HTTPException(404, "Not found")
            key = request.headers.get("authorization", "").removeprefix("Bearer ")
            uid = lab.app_user(about()["id"], key)
            member = uid and await bridge.member(uid)
            if not member:
                raise HTTPException(401, "This app isn't connected any more. Connect it again on 6mans.com.")
            if not in_lab({"id": uid, **member}):
                raise HTTPException(403, "You're not in the Replay Copilot beta any more. Join it again on 6mans.com." if may_lab({"id": uid, **member}) else "Replay Copilot is staff only for now, so nothing is sent. Your games there are kept.")
            lab.app_step(key, 2 if request.url.path.endswith("/me") else 3)
            return {"id": uid, **member}

        @app.get("/api/lab/app/me")
        async def lab_app_me(request: Request):
            user = await app_user(request)
            return {"name": user["name"], "how": lab.app_share(about()["id"], user["id"])}

        @app.get("/api/lab/app/epic")
        async def lab_app_epic():
            """The app asks this before every use of an Epic sign-in."""
            return {"on": not EPIC_PAUSED, "say": EPIC_PAUSED}

        @app.get("/api/lab/app/waiting")
        async def lab_app_waiting(request: Request, seen: str = ""):
            """The same for the app's own page. Answers when something changed from `seen`, or after a while if nothing did."""
            user, until = await app_user(request), time.monotonic() + LISTEN
            event, waiting = asyncio.Event(), watchers(ASKED.get()[0])
            waiting.add(event)
            try:
                while True:
                    event.clear()
                    got = now_waiting(user["id"])
                    tag = hashlib.sha256(json.dumps({**got, "now": 0}).encode()).hexdigest()[:12]
                    left = until - time.monotonic()
                    if tag != seen or left <= 0 or closing.is_set():
                        return {**got, "tag": tag}
                    try:
                        await asyncio.wait_for(event.wait(), left)
                    except TimeoutError:
                        pass
            finally:
                waiting.discard(event)

        @app.post("/api/lab/app/seen")
        async def lab_app_seen(request: Request, body: ShareIn):
            """The same choice, picked in the app."""
            return {"how": lab.app_share(about()["id"], (await app_user(request))["id"], body.how)}

        @app.post("/api/lab/app/replay")
        async def lab_app_replay(request: Request):
            """A replay from the coach app. The site works out which of the player's matches it belongs to."""
            user = await app_user(request)
            share = lab.app_share(about()["id"], user["id"])
            not_too_many(user)
            with tell_failed(user["name"] if share == "public" else ""), replay.job():
                got = await sort_out(user, await body_of(request), strict=True, hint=unquote(request.headers.get("x-me", ""))[:64], share=share)
            if "who" in got:
                raise QueueError("This isn't from a 6mans match, and I couldn't tell which player is you. Add it on the Live match page once, and I'll know next time.")
            return noted(user, got, share)

        def not_too_many(user):
            left = lab.wait_for(about()["id"], user["id"])
            if left:
                hours = max(1, round(left / 3600))
                raise HTTPException(429, f"That's {MOST_A_DAY} replays in 24 hours, which is the limit for now. You can add more in about {hours} {'hour' if hours == 1 else 'hours'}.", {"X-Limit": "1"})

        def noted(user, got, share):
            """Counts a new upload towards the daily limit, and tells the copilot-log channel."""
            if "who" not in got and not got.get("again"):
                lab.sent(about()["id"], user["id"])
            guid = got.pop("guid", "")
            if not got.get("there"):
                tell_added(got, user["name"], share, guid)
            page = f"/match/{got['id']}" if got.get("id") else f"/lab#/replay/{guid}" if guid else ""
            return {**got, "page": page} if page else got

        @app.post("/api/lab/app/ball")
        async def lab_app_ball(request: Request, body: BallIn):
            """Where the app put the same replay on ballchasing, for the copilot-log post. Only sent for public ones."""
            user = await app_user(request)
            if lab.game(*asked(), body.match.upper(), "summary", user["id"]):
                lab.set_ball(about()["id"], {body.match.upper(): body.id})
            if lab.news:
                lab.news.linked(user["name"], body.match, f"https://ballchasing.com/replay/{body.id}")
            return {"ok": True}

        async def body_of(request):
            data = bytearray()
            async for part in request.stream():
                data += part
                if len(data) > replay.BIGGEST:
                    raise QueueError("That file is too big to be a replay.")
            return bytes(data)

        async def sort_out(user, data, pick="", strict=False, hint="", share="me"):
            """Put a replay where it belongs: with the 6mans match it's from, or else with the player's own games.
            strict: when it's from a 6mans match but can't count, say why, and don't keep it as their own.
            hint: the player the app saw them play as."""
            ident, uid = about()["id"], user["id"]
            props = await asyncio.to_thread(replay.parse, data)
            plain = replay.interpret(props, [])
            guid, result = plain["picture"].removeprefix("replay:"), {"winner": plain["winner"], "score": plain["score"]}
            named = lambda m: f"{engine._one('SELECT name FROM queues WHERE id=?', m['queue_id'])['name']} #{m['id']}"
            found = lab.match_of(engine, guid)
            m = found and engine.match(found["id"])
            if m and uid in {p["id"] for p in engine.match_view(m)["players"]}:
                if strict and lab.has(ident, guid):
                    return {**result, "match": named(m), "id": m["id"], "again": True, "there": True}
                if not lab.has(ident, guid):
                    await asyncio.to_thread(replay.read, data, engine.match_view(m)["players"], True)
                return {**result, "match": named(m), "id": m["id"], "again": True}
            best, note = None, ""
            for o in engine.awaiting_replays(uid):
                players = engine.match_view(engine.match(o["id"]))["players"]
                got = replay.interpret(props, players)
                if got["at"] and not o["from"] - 60 <= got["at"] <= (o["to"] or time.time()) + 3600:
                    continue
                if got["fits"] * 2 > len(players) and (not best or got["fits"] > best[0]):
                    best = got["fits"], o, players
            if best:
                reading = await asyncio.to_thread(replay.read, data, best[2], True)
                try:
                    if engine.add_replay(best[1]["id"], uid, reading) != "ask":
                        return {"match": best[1]["name"], "id": best[1]["id"], "winner": reading["winner"], "score": reading["score"], "guid": guid}
                    raise QueueError("I didn't recognise everyone, or the game ended early. Post it in the match's Discord channel, so the players can confirm it.")
                except QueueError as why:
                    if strict:
                        raise
                    note = f"It didn't count for {best[1]['name']}: {why}"
            names = [r["name"] for r in plain["rows"]]
            known = {replay.plain(n) for n in (engine.ign(uid), user["name"], *lab.names(ident, uid))} - {""}
            mine = [pick] if pick in names else [n for n in names if replay.plain(n) in known]
            saved = str(props.get("PlayerName") or "")[:32]
            if strict and len(mine) != 1:  # from the app, so it was played and saved on this player's own PC
                mine = [n for n in names if n in (hint, saved)][:1] if hint not in names else [hint]
            if len(mine) != 1:
                return {"who": names, "saved": saved}
            if names.count(mine[0]) > 1:
                raise QueueError("Two players in that game have the same name, so I can't tell which one is you.")
            if pick:
                lab.remember(ident, uid, pick)
            again = lab.has_own(ident, uid, guid)
            if not again:
                if lab.own_full(ident, uid):
                    raise HTTPException(429, "Still reading your other replays. Try this one again in a minute.")
                await asyncio.to_thread(lab.hold_own, data, ident, uid, guid, mine[0])
            if share != "me" and not (strict and again):  # sending a file again must not open a game they made private
                lab.share(ident, uid, guid, share)
            return {**result, "match": "your own games", "own": True, "again": again, "note": note, "guid": guid}

        @app.post("/api/lab/replay")
        async def lab_add(request: Request, me: str = "", share: Literal["me", "unlisted", "public"] = "me"):
            """Any replay, as the request's body. `me` is the player's name in it, when the site had to ask.
            `share` is who can see it, if it goes with the player's own games."""
            user = await lab_user(request)
            not_too_many(user)
            if lab.own_full(about()["id"], user["id"]):  # checked before the upload, which can be big
                raise HTTPException(429, "Still reading your other replays. Try this one again in a minute.")
            with tell_failed(user["name"] if share == "public" else ""), replay.job():
                return noted(user, await sort_out(user, await body_of(request), me, share=share), share)

        @app.get("/api/lab/own")
        async def lab_own(request: Request):
            """How many of your own games are still to be read, and how many couldn't be."""
            key = about()["id"], (await lab_user(request))["id"]
            return {"waiting": lab.own_waiting(*key), "failed": lab.failed.get(key, 0)}

        @app.get("/api/lab/own/{guid}")
        async def lab_own_game(request: Request, guid: str):
            """Whether a game is one of your own, and who can see it."""
            user, ident = await lab_user(request), about()["id"]
            return {"mine": lab.has_own(ident, user["id"], guid), "how": lab.sharing(ident, user["id"]).get(guid, "me")}

        @app.post("/api/lab/own/{guid}/share")
        async def lab_own_share(request: Request, guid: str, body: ShareIn):
            user, ident = await lab_user(request), about()["id"]
            if not lab.has_own(ident, user["id"], guid):
                raise HTTPException(404, "That isn't one of your own games.")
            lab.share(ident, user["id"], guid, body.how)
            return {"how": body.how}

        @app.get("/api/lab/shared")
        async def lab_shared(request: Request):
            """Games players made public."""
            await lab_user(request)
            return lab.public(*asked())

        @app.post("/api/lab/own/{guid}/remove")
        async def lab_own_remove(request: Request, guid: str):
            lab.drop_own(about()["id"], (await lab_user(request))["id"], guid)
            return {"ok": True}

        @app.get("/api/lab/coach-app")
        async def lab_coach_app(request: Request):
            """The Windows app that live coaching needs."""
            await lab_user(request)
            if APP_PAUSED or not APP_FILE.exists():
                raise QueueError("The app is coming soon. Until then, you can upload replays on the Live match page.")
            return FileResponse(APP_FILE, filename="Replay Copilot.exe", media_type="application/octet-stream", headers={"Cache-Control": "private, no-cache"})

        @app.get("/lab")
        async def lab_page():
            return Response(assets.lab_page(), media_type="text/html")  # no data in it: the page asks for that, and lab_user decides

        @app.get("/lab-files/{version}/{name:path}")
        async def lab_file(request: Request, name: str, version: str):
            keep = "public, max-age=31536000, immutable" if version == assets.lab_version() else "no-cache"
            film = assets.lab_film(name)
            if film:
                return FileResponse(film, media_type="image/webp" if film.suffix == ".webp" else "video/webm", headers={"Cache-Control": keep})
            found = assets.lab_file(name, request.headers.get("accept-encoding", ""))
            if not found:
                raise HTTPException(404, "Not found")
            return Response(found[0], media_type=found[1], headers={"Cache-Control": keep, "Content-Encoding": found[2], "Vary": "Accept-Encoding"})

    @app.get("/api/queues/{qid}/leaderboard")
    async def leaderboard(request: Request, qid: int, season: int = 0):
        user = await current(request)  # leaderboards are open to everyone
        q = engine.queue(qid)
        if not user and not settings.public_view and q["archived"]:
            raise HTTPException(401, "Sign in to see this.")
        return {"queue": {"id": qid, "name": q["name"], "season": q["season"],
                          "placements": json.loads(q["config"])["placements"]},
                "season": season or q["season"], "players": engine.leaderboard(qid, season or None),
                "wrap": engine.season_wrap(qid, season) if 0 < season < q["season"] else None,
                "champions": engine.champions(qid)}

    @app.get("/api/queues/{qid}/calculate")
    async def calculate(qid: int, blue: str = "", orange: str = "", games: int = 100):
        return engine.calculate(qid, blue[:200], orange[:200], games)  # made-up teams, so open to everyone

    @app.get("/api/players")
    async def players(request: Request):
        await viewer(request)
        return {"players": [dict(r) for r in engine._all(
            "SELECT id, name FROM users WHERE id IN (SELECT user_id FROM match_players UNION SELECT user_id "
            "FROM ratings) ORDER BY name COLLATE NOCASE")]}

    @app.get("/api/compare/{a}/{b}")
    async def compare(request: Request, a: str, b: str):
        await viewer(request)
        return engine.compare(a, b)

    @app.get("/api/players/{uid}")
    async def profile(request: Request, uid: str):
        await viewer(request)
        return {**engine.profile(uid), "matches": [engine.match_view(m) for m in engine.history(uid=uid, limit=50)]}

    @app.get("/api/players/{uid}/matches/{qid}")
    async def behind(request: Request, uid: str, qid: int):
        await viewer(request)
        return engine.behind(uid, qid)

    # ---------- playing ----------
    @app.post("/api/queues/{qid}/join")
    async def join(request: Request, qid: int):
        uid = await player(request)
        await bridge.check_roles(qid, uid)
        engine.join(qid, uid)
        return {"ok": True}

    @app.post("/api/queues/{qid}/stay")
    async def stay(request: Request, qid: int):
        engine.stay(qid, await player(request))
        return {"ok": True}

    @app.post("/api/queues/{qid}/leave")
    async def leave(request: Request, qid: int):
        engine.leave(qid, await player(request))
        return {"ok": True}

    @app.post("/api/matches/{mid}/ready")
    async def ready(request: Request, mid: int):
        engine.ready(mid, await player(request))
        return {"ok": True}

    @app.post("/api/matches/{mid}/decline")
    async def decline(request: Request, mid: int):
        engine.decline(mid, await player(request))
        return {"ok": True}

    @app.post("/api/matches/{mid}/vote")
    async def vote(request: Request, mid: int, body: VoteIn):
        engine.vote(mid, await player(request), body.kind, body.choice)
        return {"ok": True}

    @app.post("/api/matches/{mid}/pick")
    async def pick(request: Request, mid: int, body: UserIn):
        engine.pick(mid, await player(request), body.user_id)
        return {"ok": True}

    @app.post("/api/matches/{mid}/mvp")
    async def mvp(request: Request, mid: int, body: UserIn):
        engine.vote_mvp(mid, await player(request), body.user_id)
        return {"ok": True}

    @app.post("/api/matches/{mid}/rematch")
    async def rematch(request: Request, mid: int):
        engine.vote_rematch(mid, await player(request))
        return {"ok": True}

    # ---------- staff ----------
    @app.get("/api/admin")
    async def admin(request: Request):
        await staff(request)
        return {"ladders": engine.ladders(), "serverwide": engine.get_meta("serverwide"),
                "scoreboards_ready": bool(getattr(getattr(bridge, "reader", None), "ready", False)), "bans": engine.bans(), "audit": engine.audit_log(), "ranks": engine.ranks(),
                "news": engine.get_meta("news", NEWS), "channels": bridge.channels(),
                "voice_channels": bridge.voice_channels(), "roles": bridge.roles(),
                "lab": {"role": engine.get_meta("lab_role") or "", "ranks": bool(lab.db.execute("SELECT 1 FROM apps WHERE server=?", (f"{about()['id']}:ranks",)).fetchone()), "ranked": len(lab.real(about()["id"]))} if lab and about()["home"] else None,
                "users": [dict(r) for r in engine._all("SELECT id,name FROM users ORDER BY name COLLATE NOCASE")],
                "queues": [engine.queue_view(q) for q in engine.queues()]}

    @app.get("/api/admin/activity")
    async def activity(request: Request, days: int = 30):
        await staff(request)
        return {**engine.activity(max(1, min(days, 365))), "fairness": engine.fairness(max(1, min(days, 365)))}

    @app.get("/api/admin/log")
    async def history_log(request: Request, problems: bool = False, find: str = "", before: float = 0):
        """The bot's own log. It covers every server, so only the home server's staff can read it."""
        await staff(request)
        if not box or not about()["home"]:
            raise HTTPException(403, "Only the bot owner's staff can read the log.")
        return {**await asyncio.to_thread(box.read, problems, find[:100], before), **await asyncio.to_thread(box.health)}

    @app.post("/api/admin/queues/{qid}/lock")
    async def lock(request: Request, qid: int):
        engine.set_locked(qid, True, await staff(request))
        return {"ok": True}

    @app.post("/api/admin/queues/{qid}/unlock")
    async def unlock(request: Request, qid: int):
        engine.set_locked(qid, False, await staff(request))
        return {"ok": True}

    def check_channels(body):
        allowed = {c["id"] for c in bridge.channels()} | {""}
        if body.channel_id not in allowed or str(body.config.get("results_channel_id", "")) not in allowed:
            raise QueueError("The bot can't see that channel.")
        voice = {c["id"] for c in bridge.voice_channels()} | {""}
        if any(str(body.config.get(k, "")) not in voice for k in ("lobby_channel_id", "return_channel_id")):
            raise QueueError("The bot can't see that voice channel.")

    @app.post("/api/admin/queues")
    async def create_queue(request: Request, body: QueueIn):
        uid = await staff(request)
        check_channels(body)
        return {"id": engine.create_queue(body.name, body.config, uid, body.channel_id)}

    @app.put("/api/admin/queues/{qid}")
    async def update_queue(request: Request, qid: int, body: QueueIn):
        uid = await staff(request)
        check_channels(body)
        engine.update_queue(qid, uid, body.name, body.config, body.channel_id)
        return {"ok": True}

    @app.delete("/api/admin/queues/{qid}")
    async def delete_queue(request: Request, qid: int):
        engine.archive_queue(qid, await staff(request))
        return {"ok": True}

    @app.post("/api/admin/queues/{qid}/season")
    async def season(request: Request, qid: int):
        engine.new_season(qid, await staff(request))
        return {"ok": True}

    @app.post("/api/admin/queues/{qid}/clear")
    async def clear(request: Request, qid: int):
        engine.clear_queue(qid, await staff(request))
        return {"ok": True}

    @app.post("/api/admin/queues/{qid}/mmr")
    async def set_mmr(request: Request, qid: int, body: RatingIn):
        uid = await staff(request)
        engine.set_mmr(qid, await known(body.user_id), body.mmr, uid)
        return {"ok": True}

    @app.put("/api/admin/ranks")
    async def ranks(request: Request, body: RanksIn):
        engine.set_ranks(body.ranks, await staff(request))
        return {"ok": True}

    @app.post("/api/admin/bans")
    async def ban(request: Request, body: BanIn):
        uid = await staff(request)
        engine.ban(await known(body.user_id), body.minutes * 60, body.reason, uid)
        return {"ok": True}

    @app.delete("/api/admin/bans/{target}")
    async def unban(request: Request, target: str):
        engine.unban(target, await staff(request))
        return {"ok": True}

    @app.post("/api/admin/matches/{mid}/result")
    async def result(request: Request, mid: int, body: ResultIn):
        uid = await staff(request)
        if body.result not in RESULTS:
            raise QueueError("Pick Blue Team, Orange Team, tie or cancel.")
        change = lambda: engine.set_result(mid, RESULTS[body.result], uid)
        if body.preview:
            return engine.preview(change)
        change()
        return {"ok": True}

    @app.post("/api/admin/matches/{mid}/replace")
    async def replace(request: Request, mid: int, body: ReplaceIn):
        uid, new = await staff(request), await known(body.new)
        change = lambda: engine.replace_player(mid, body.out, new, uid)
        if body.preview:
            return engine.preview(change)
        change()
        return {"ok": True}

    @app.post("/api/admin/queues/{qid}/stats")
    async def edit_stats(request: Request, qid: int, body: StatsIn):
        uid, board = await staff(request), engine.board(qid)
        people = body.users or [p["id"] for p in engine.leaderboard(qid)]
        plan = engine.plan_edits(board, people, {body.stat: (body.action, body.value)})
        if body.preview:
            return {"plan": plan}
        skipped = [x["name"] for x in plan if x["before"] != body.seen.get(x["id"])]
        return {"skipped": skipped + engine.apply_edits(
            board, [x for x in plan if x["before"] == body.seen.get(x["id"])], uid, "website")}

    @app.get("/api/admin/queues/{qid}/sheet")
    async def get_sheet(request: Request, qid: int):
        await staff(request)
        return Response(engine.stats_sheet(qid), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="stats_{qid}.csv"'})

    @app.post("/api/admin/queues/{qid}/sheet")
    async def put_sheet(request: Request, qid: int, body: SheetIn):
        uid = await staff(request)
        if len(body.text) > 2_000_000:
            raise QueueError("That file is too big.")
        plan, skipped = engine.read_sheet(qid, body.text)
        if body.preview:
            return {"plan": plan, "skipped": skipped}
        return {"skipped": skipped + engine.apply_edits(engine.board(qid), plan, uid, "CSV")}

    @app.post("/api/admin/queues/{qid}/link")
    async def link_stats(request: Request, qid: int, body: LinkIn):
        engine.link_stats(qid, body.name.strip() or None, await staff(request))
        return {"ok": True}

    @app.post("/api/admin/news")
    async def news(request: Request, body: NewsIn):
        """The announcement under the menu. Empty takes it down."""
        uid, text = await staff(request), " ".join(body.text.split())
        if not about()["home"]:
            raise HTTPException(404, "Not found")
        engine.set_meta("news", {"text": text, "link": body.link if text else ""})
        engine.audit(uid, f"set the announcement to: {text}" if text else "took the announcement down")
        return {"ok": True}

    @app.post("/api/admin/lab")
    async def lab_role(request: Request, body: LinkIn):
        """Who can join the Replay Copilot beta, besides staff: a role, everyone, or nobody when empty."""
        uid, role = await staff(request), body.name.strip()
        if not lab or not about()["home"]:
            raise HTTPException(404, "Not found")
        name = "everyone" if role == EVERYONE else next((r["name"] for r in bridge.roles() if r["id"] == role), None)
        if role and not name:
            raise QueueError("That role isn't in the server any more.")
        engine.set_meta("lab_role", role or None)
        engine.audit(uid, "opened the Replay Copilot beta to everyone" if role == EVERYONE else f"opened Replay Copilot to the {name} role" if role else "made Replay Copilot staff only")
        return {"ok": True}

    @app.post("/api/admin/lab/ranks")
    async def lab_ranks_key(request: Request, body: OptIn):
        """Connect the PC that sends Rocket League ranks, or disconnect it and forget the ranks."""
        uid = await staff(request)
        if not lab or not about()["home"]:
            raise HTTPException(404, "Not found")
        lab.real_forget(about()["id"]) if not body.on else lab.app_forget_all(f"{about()['id']}:ranks")
        engine.audit(uid, "connected a PC that sends Rocket League ranks" if body.on else "turned off Rocket League ranks")
        return {"key": lab.app_key(f"{about()['id']}:ranks", uid) if body.on else ""}

    @app.post("/api/admin/serverwide")
    async def serverwide(request: Request, body: LinkIn):
        engine.serverwide_stats(body.name.strip() or None, await staff(request))
        return {"ok": True}

    @app.post("/api/admin/transfer")
    async def transfer(request: Request, body: CarryIn):
        uid = await staff(request)
        if body.preview:
            return {"plan": engine.plan_transfer(body.source, body.target, body.how, body.blend)[0][1]}
        engine.transfer(body.source, body.target, body.how, body.blend, uid)
        return {"skipped": []}

    @app.post("/api/admin/matches/{mid}/sub")
    async def sub(request: Request, mid: int, body: SubIn):
        uid = await staff(request)
        engine.substitute(mid, body.out, await known(body.new), uid)
        return {"ok": True}

    # ---------- demo ----------
    if demo:
        @app.post("/api/demo/login")
        async def demo_login(request: Request, body: UserIn):
            if body.user_id not in {u["id"] for u in demo.logins()}:
                raise HTTPException(400, "Unknown demo player")
            request.session.update(uid=body.user_id)
            return {"ok": True}

        @app.post("/api/demo/fill/{qid}")
        async def demo_fill(request: Request, qid: int):
            demo.fill(qid, await player(request))
            return {"ok": True}

    # ---------- pages ----------
    @app.get("/static/{name}")
    async def static(name: str, v: str = ""):
        if name not in assets.KINDS:
            raise HTTPException(404, "Not found")
        content, version = assets.load(name)
        keep = "public, max-age=31536000, immutable" if v == version else "no-cache"
        return Response(content, media_type=assets.KINDS[name], headers={"Cache-Control": keep})

    @app.get("/favicon.ico")
    async def favicon(v: str = ""):
        return await static("favicon.ico", v)

    @app.get("/static/ranks/{name}")
    async def rank_picture(name: str):
        if name not in RANK_PICTURES:
            raise HTTPException(404, "Not found")
        return FileResponse(assets.STATIC / "ranks" / name, headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/static/tiers/{name}")
    async def tier_picture(name: str):
        if name not in TIER_PICTURES:
            raise HTTPException(404, "Not found")
        return FileResponse(assets.STATIC / "tiers" / name, headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/static/guide/{name}")
    async def guide_picture(name: str):
        if name not in GUIDE_PICTURES:
            raise HTTPException(404, "Not found")
        return FileResponse(assets.STATIC / "guide" / name, headers={"Cache-Control": "public, max-age=3600"})

    @app.get("/static/modes/{name}")
    async def mode_picture(name: str):
        if name not in MODE_PICTURES:
            raise HTTPException(404, "Not found")
        return FileResponse(assets.STATIC / "modes" / name, headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/api/pages/{name}")
    async def written(name: str):
        if not any(name in names for _, names in DOCS):
            raise HTTPException(404, "Not found")
        text = {n: (PAGES / f"{n}.md").read_text(encoding="utf-8") for _, names in DOCS for n in names}
        return {"text": text[name], "menu": [
            {"name": group, "pages": [{"id": n, "title": text[n].split("\n", 1)[0].lstrip("# ").strip()} for n in names]}
            for group, names in DOCS]}

    @app.post("/api/support")
    async def ask_support(request: Request):
        """The contact form. Open to people who can't sign in too, since that may be what's wrong."""
        data = bytearray()
        async for part in request.stream():
            data += part
            if len(data) > support.BIGGEST:
                raise HTTPException(413, "That's too much at once. Leave out a picture.")
        try:
            body = support.SupportIn.model_validate_json(bytes(data))
        except ValidationError as e:
            short = any(x["loc"] == ("what",) and x["type"] == "value_error" for x in e.errors())
            raise HTTPException(422, "Say a bit more about what went wrong." if short else "Something in the form is too long or missing.") from None
        if demo:
            support.opened(body.pictures)
            return {"number": 1}
        if not desk:
            raise HTTPException(503, "The contact form isn't set up here.")
        user = await current(request)
        uid = request.session.get("uid") or ""
        if not uid and support.captcha() and not await support.is_person(body.human):
            raise QueueError("Tick the box that says you're a person, then send it again.")
        address = request.headers.get("fly-client-ip") or (request.client.host if request.client else "")
        return {"number": await desk.take(body, uid, user["name"] if user else "", address)}

    @app.get("/healthz")
    async def health():
        """Whether it's up, and whether now would be a bad time to restart it."""
        engines = [s.engine for s in servers.servers.values()] if servers else [main_engine]
        matches = sum(len(e.open_matches()) for e in engines)
        queued = sum(e._one("SELECT COUNT(*) n FROM entries")["n"] for e in engines)
        return {"ok": True, "busy": bool(matches or replay.jobs), "matches": matches, "replays": len(replay.jobs), "queued": queued}

    @app.get("/{path:path}")
    async def page(path: str):
        if path.startswith(("api/", "auth/")):
            raise HTTPException(404, "Not found")
        return Response(assets.index(), media_type="text/html")

    return app
