"""Replay Copilot: watch a match's games in 3D, and coaching from your own.

A replay reaches the site the way it always has (web.py, screenshots.py). replay.read passes a copy here, which waits on
disk until its game counts towards a match. Then worker.py reads it in full and the copy is deleted. What it found is
kept in lab.db, apart from the bot's own data, so the nightly backup stays small.
"""
import asyncio
import gzip
import hashlib
import json
import logging
import os
import re
import secrets
import sqlite3
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ..blackbox import costly
from . import library, tiers
from .board import KEYS, ranked as ranked_entry

log = logging.getLogger("inhouse.lab")
HERE = Path(__file__).parent
WAIT = 86400  # how long a copy waits for its game to count: players may still have to confirm it
ROOM = 150_000_000  # for copies that are waiting
BUDGET = 600_000_000  # for lab.db, on a 1 GB disk. The oldest games go first. A game takes about 0.3 MB
SLOWEST = 180  # seconds for one replay
TRIES = 3
LEARN_EVERY = 86400  # seconds between tries at training better models (learn.py)
LEARN_FROM = 10  # new games since the last try
LESSONS = 1500  # games kept to learn from, about 0.1 MB each
OWN_ROOM = 100_000_000  # the part of ROOM that players' own games may fill, so a 6mans game always fits
DAY, MOST_A_DAY = 86400, 100  # replays one player can send in any 24 hours, from the site and the app together
OWN_WAIT = 30  # a player's own games that may wait at once
TYPED = 200  # typed-in games kept for each player


class Burst:
    """How long the server can still run at full speed. Fly gives a small server 1/16 of a processor and lets it save up
    what it doesn't use. When the savings are gone, the bot and the site slow down for everybody, so players' own games
    only use what's above KEEP. https://docs.fly.io/machines/cpu-performance"""
    SHARE, MOST, FRESH = .0625, 500, 5  # saved per second, the most it can save, and what a new server starts with
    KEEP = 20  # seconds left alone for the bot, the site and 6mans games
    ONE = 3  # about what one replay takes
    LEARN = 300  # training takes minutes, so it waits for a quiet hour or so

    def __init__(self, clock=time.monotonic, used=None):
        self.clock, self.used = clock, used or self._used
        self.at, self.spent, self.saved = clock(), self.used(), self.FRESH

    @staticmethod
    def _used():
        """Seconds of processor time the whole server has used, or None where there's no such limit."""
        try:
            user, nice, system = Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:4]
            return (int(user) + int(nice) + int(system)) / os.sysconf("SC_CLK_TCK")
        except (OSError, AttributeError, ValueError):
            return None

    def left(self):
        now, spent = self.clock(), self.used()
        if spent is None:
            return self.MOST
        self.saved = max(0, min(self.MOST, self.saved + (now - self.at) * self.SHARE - (spent - self.spent)))
        self.at, self.spent = now, spent
        return self.saved


def worker_path():
    return HERE / "worker.py"


class Lab:
    def __init__(self, folder, budget=BUDGET, clock=time.time):
        self.folder, self.budget, self.clock = Path(folder), budget, clock
        self.waiting = self.folder / "waiting"
        self.waiting.mkdir(parents=True, exist_ok=True)
        self.lessons, self.model = self.folder / "lessons", self.folder / "model.json"
        self.lessons.mkdir(exist_ok=True)
        self.wake, self.reading, self.swept = asyncio.Event(), None, 0
        self.burst, self.served = Burst(), {}  # served: {(server, user): when one of their own games was last read}
        self.news = None  # a CopilotLog, when there's a bot to post with
        self.failed = {}  # {(server, user): how many of their own games couldn't be read since the start}
        self.db = sqlite3.connect(self.folder / "lab.db", isolation_level=None, check_same_thread=False)
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=NORMAL;
            CREATE TABLE IF NOT EXISTS games(server TEXT, guid TEXT, match_id INTEGER, epoch INTEGER, summary BLOB, slim BLOB,
                                             frames BLOB, board TEXT, PRIMARY KEY(server, guid));
            CREATE INDEX IF NOT EXISTS by_match ON games(server, match_id);
            CREATE TABLE IF NOT EXISTS lines(server TEXT, guid TEXT, user_id TEXT, epoch INTEGER, line BLOB,
                                             PRIMARY KEY(server, user_id, guid));
            CREATE TABLE IF NOT EXISTS typed(id INTEGER PRIMARY KEY, server TEXT, user_id TEXT, epoch INTEGER, data TEXT);
            CREATE TABLE IF NOT EXISTS apps(server TEXT, user_id TEXT, hash TEXT UNIQUE, made INTEGER, PRIMARY KEY(server, user_id));
            CREATE TABLE IF NOT EXISTS app_steps(hash TEXT PRIMARY KEY, step INTEGER, at INTEGER);
            CREATE TABLE IF NOT EXISTS beta(server TEXT, user_id TEXT, joined INTEGER, PRIMARY KEY(server, user_id));
            CREATE TABLE IF NOT EXISTS marks(server TEXT, mark TEXT, user_id TEXT, PRIMARY KEY(server, mark));
            CREATE TABLE IF NOT EXISTS real(server TEXT, mark TEXT, data TEXT, PRIMARY KEY(server, mark));
            CREATE TABLE IF NOT EXISTS real_games(server TEXT, mark TEXT, guid TEXT, data TEXT, PRIMARY KEY(server, mark, guid));
            CREATE TABLE IF NOT EXISTS ball(server TEXT, guid TEXT, id TEXT, PRIMARY KEY(server, guid));
            CREATE TABLE IF NOT EXISTS match_ranks(server TEXT, guid TEXT, data TEXT, PRIMARY KEY(server, guid));
            CREATE TABLE IF NOT EXISTS own(server TEXT, guid TEXT, user_id TEXT, epoch INTEGER, line BLOB, summary BLOB, frames BLOB,
                                           PRIMARY KEY(server, user_id, guid));
            CREATE TABLE IF NOT EXISTS shared(server TEXT, guid TEXT, user_id TEXT, how TEXT, PRIMARY KEY(server, user_id, guid));
            CREATE TABLE IF NOT EXISTS app_share(server TEXT, user_id TEXT, how TEXT, PRIMARY KEY(server, user_id));
            CREATE TABLE IF NOT EXISTS called(server TEXT, user_id TEXT, name TEXT, PRIMARY KEY(server, user_id, name));
            CREATE INDEX IF NOT EXISTS typed_by ON typed(server, user_id);
            CREATE TABLE IF NOT EXISTS sent(server TEXT, user_id TEXT, at REAL);
            CREATE INDEX IF NOT EXISTS sent_by ON sent(server, user_id, at);
            CREATE TABLE IF NOT EXISTS ranked(server TEXT, user_id TEXT, guid TEXT, row TEXT, PRIMARY KEY(server, user_id, guid));
            CREATE TABLE IF NOT EXISTS heat(server TEXT, user_id TEXT, guid TEXT, data TEXT, PRIMARY KEY(server, user_id, guid));
        """)
        for server, uid, guid, line in self.db.execute("SELECT o.server, o.user_id, o.guid, o.line FROM own o LEFT JOIN ranked r "
                "ON r.server=o.server AND r.user_id=o.user_id AND r.guid=o.guid WHERE r.guid IS NULL").fetchall():
            self._rank(server, uid, guid, gzip.decompress(line))  # games added before there was a ranked leaderboard

        if self.db.execute("PRAGMA user_version").fetchone()[0] < 1:
            self._be_fair()
            self.db.execute("PRAGMA user_version=1")
        # Kickoff heights and missing names for games read before those were looked after. Done by work(), a game at a time: all at once is too much for the disk.
        self.unlifted = [(table, *key) for table in ("own", "games") for key in self.db.execute(f"SELECT server, guid{', user_id' if table == 'own' else ''} FROM {table}")] \
            if self.db.execute("PRAGMA user_version").fetchone()[0] < 3 else []

    def _lift_next(self):
        table, *key = self.unlifted.pop()
        where = f"server=? AND guid=?{' AND user_id=?' if table == 'own' else ''}"
        squeeze = lambda g: gzip.compress(json.dumps(g, separators=(",", ":")).encode(), 6)
        try:
            self._name_codes(table, where, key)
            row = self.db.execute(f"SELECT summary, frames FROM {table} WHERE {where}", key).fetchone()
            g = json.loads(gzip.decompress(row[0])) if row else {}
            if row and library.lift(g, row[1]):
                lines = "own" if table == "own" else "lines"
                self.db.execute(f"UPDATE {table} SET summary=? WHERE {where}", (squeeze(g), *key))
                for uid, raw in self.db.execute(f"SELECT user_id, line FROM {lines} WHERE {where}", key).fetchall():
                    new = {**json.loads(gzip.decompress(raw)), **{k: v for k, v in library.row(g, f"discord:{uid}").items() if k == "kicks"}}
                    self.db.execute(f"UPDATE {lines} SET line=? WHERE server=? AND guid=? AND user_id=?", (squeeze(new), key[0], key[1], uid))
        except (KeyError, TypeError, ValueError, IndexError, OSError, struct.error) as e:  # one odd game must not stop the rest
            log.info("No kickoff heights for one game: %s", e)
        if not self.unlifted:
            self.db.execute("PRAGMA user_version=3")

    def _name_codes(self, table, where, key):
        """Takes account IDs that were shown as names out of a game that's already saved."""
        row = self.db.execute(f"SELECT summary FROM {table} WHERE {where}", key).fetchone()
        found = library.codes(json.loads(gzip.decompress(row[0])).get("players", [])) if row else {}
        if not found:
            return
        new = {json.dumps(code): json.dumps(self._seen_as(key[0], key[2], who) if table == "own" else library.unnamed(who)) for code, who in found.items()}

        def clean(raw):
            text = gzip.decompress(raw).decode()
            for code, name in new.items():
                text = text.replace(code, name)
            return gzip.compress(text.encode(), 6)
        for name, columns in (("own", ("summary", "line")),) if table == "own" else (("games", ("summary", "slim")), ("lines", ("line",))):
            for column in columns:
                for rowid, raw in self.db.execute(f"SELECT rowid, {column} FROM {name} WHERE {where}", key).fetchall():
                    self.db.execute(f"UPDATE {name} SET {column}=? WHERE rowid=?", (clean(raw), rowid))

    def _seen_as(self, server, uid, who):
        """What a player with no name in one game was called in this player's other games, the newest first."""
        for (raw,) in self.db.execute("SELECT line FROM own WHERE server=? AND user_id=? ORDER BY epoch DESC LIMIT 1000", (server, uid)):
            text = gzip.decompress(raw).decode()
            for p in json.loads(text).get("players", []) if who in text else []:
                if p["id"] == who and p["name"] != library.unnamed(who) and who != library.guest(f"epic:{p['name']}") and who != library.guest(f"steam:{p['name']}"):
                    return p["name"]
        return library.unnamed(who)

    def _be_fair(self):
        """Games read before library.fair existed: drop the mistakes that weren't. One game at a time, as the server is small."""
        squeeze = lambda g: gzip.compress(json.dumps(g, separators=(",", ":")).encode(), 6)

        def line(raw, g, uid):
            old, new = json.loads(gzip.decompress(raw)), library.row(g, f"discord:{uid}")
            return squeeze({**old, **{k: new[k] for k in ("h", "hc", "oh") if k in new}})
        def game(server, guid):
            summary, slim = self.db.execute("SELECT summary, slim FROM games WHERE server=? AND guid=?", (server, guid)).fetchone()
            g, short = library.fair(json.loads(gzip.decompress(summary))), json.loads(gzip.decompress(slim))
            short["players"] = g["players"]
            rows = [(line(raw, g, uid), server, guid, uid) for uid, raw in self.db.execute("SELECT user_id, line FROM lines WHERE server=? AND guid=?", (server, guid)).fetchall()]
            self.db.execute("UPDATE games SET summary=?, slim=? WHERE server=? AND guid=?", (squeeze(g), squeeze(short), server, guid))
            self.db.executemany("UPDATE lines SET line=? WHERE server=? AND guid=? AND user_id=?", rows)

        def own(server, guid, uid):
            summary, raw = self.db.execute("SELECT summary, line FROM own WHERE server=? AND guid=? AND user_id=?", (server, guid, uid)).fetchone()
            g = library.fair(json.loads(gzip.decompress(summary)))
            self.db.execute("UPDATE own SET summary=?, line=? WHERE server=? AND guid=? AND user_id=?", (squeeze(g), line(raw, g, uid), server, guid, uid))
        for fix, which in ((game, "SELECT server, guid FROM games"), (own, "SELECT server, guid, user_id FROM own")):
            for key in self.db.execute(which).fetchall():
                try:
                    fix(*key)
                except (KeyError, TypeError, ValueError, IndexError, OSError):  # one odd game must not keep the site from starting
                    pass

    # ---------- taking replays in ----------
    def hold(self, data, reading):
        """Keep a copy until its game counts. Called from a thread, right after the site has read who played."""
        guid = reading["picture"].removeprefix("replay:")
        if sum(f.stat().st_size for f in self.waiting.iterdir()) + len(data) > ROOM:
            log.warning("Too many replays are waiting, so one won't be in 3D.")
            return
        (self.waiting / f"{guid}.replay").write_bytes(data)
        rows = [{"name": r["name"], "id": r["id"]} for r in reading["rows"]]
        temp = self.waiting / f"{guid}.part"
        temp.write_text(json.dumps({"guid": guid, "rows": rows, "tries": 0}), encoding="utf-8")
        temp.replace(self.waiting / f"{guid}.json")

    # ---------- a player's own games: ranked, casual, anything that isn't a 6mans match.
    # Only that player can open them, unless they share one: "unlisted" opens for anyone here who has the link, and "public" is also listed ----------
    def own_waiting(self, server, uid):
        return len(list(self.waiting.glob(f"own-{server}-{uid}-*.json")))

    def own_full(self, server, uid):
        """Whether this player has to wait before sending another."""
        mine, used = self.own_waiting(server, uid), sum(f.stat().st_size for f in self.waiting.glob("own-*"))
        return mine >= OWN_WAIT or used > OWN_ROOM * (.7 if mine >= 3 else .85 if mine else 1)  # the last parts are for people with few or none waiting

    def sent(self, server, uid):
        """Note one more upload by this player."""
        self.db.execute("DELETE FROM sent WHERE at<?", (self.clock() - DAY,))
        self.db.execute("INSERT INTO sent VALUES(?,?,?)", (server, uid, self.clock()))

    def wait_for(self, server, uid):
        """Seconds until this player may send another replay. 0 when they may now."""
        row = self.db.execute("SELECT at FROM sent WHERE server=? AND user_id=? AND at>? ORDER BY at DESC LIMIT 1 OFFSET ?",
                              (server, uid, self.clock() - DAY, MOST_A_DAY - 1)).fetchone()
        return max(1, row[0] + DAY - self.clock()) if row else 0

    def hold_own(self, data, server, uid, guid, name):
        """Keep a copy until it's read. `name` is what the player is called in that game."""
        file = self.waiting / f"own-{server}-{uid}-{guid}"
        file.with_suffix(".replay").write_bytes(data)
        temp = file.with_suffix(".part")
        temp.write_text(json.dumps({"guid": guid, "own": uid, "server": server, "rows": [{"name": name, "id": uid}], "tries": 0}), encoding="utf-8")
        temp.replace(file.with_suffix(".json"))

    def has_own(self, server, uid, guid):
        return bool(self.db.execute("SELECT 1 FROM own WHERE server=? AND user_id=? AND guid=?", (server, uid, guid)).fetchone()
                    or (self.waiting / f"own-{server}-{uid}-{guid}.json").exists())

    def drop_own(self, server, uid, guid):
        for table in ("own", "ranked"):
            self.db.execute(f"DELETE FROM {table} WHERE server=? AND user_id=? AND guid=?", (server, uid, guid))
        self.share(server, uid, guid, "me")
        if not self.has(server, guid) and not self.db.execute("SELECT 1 FROM own WHERE guid=?", (guid,)).fetchone():
            (self.lessons / f"{guid}.npz").unlink(missing_ok=True)

    def share(self, server, uid, guid, how):
        """how: me, unlisted or public."""
        if how == "me":
            self.db.execute("DELETE FROM shared WHERE server=? AND user_id=? AND guid=?", (server, uid, guid))
        elif self.has_own(server, uid, guid):
            self.db.execute("INSERT OR REPLACE INTO shared VALUES(?,?,?,?)", (server, guid, uid, how))

    def app_share(self, server, uid, how=None):
        """Who can see the other games this player's coach app sends. Only them, until they pick something else."""
        if how:
            self.db.execute("INSERT OR REPLACE INTO app_share VALUES(?,?,?)", (server, uid, how))
        row = self.db.execute("SELECT how FROM app_share WHERE server=? AND user_id=?", (server, uid)).fetchone()
        return row[0] if row else "me"

    def sharing(self, server, uid):
        """{guid: unlisted or public} for this player's own games."""
        return dict(self.db.execute("SELECT guid, how FROM shared WHERE server=? AND user_id=?", (server, uid)))

    def public(self, server, engine):
        """Games players made public, newest first. Two people can share the same game, so it's listed once."""
        out = {}
        for guid, uid, line in self.db.execute("SELECT o.guid, o.user_id, o.line FROM own o JOIN shared s ON s.server=o.server AND s.user_id=o.user_id AND s.guid=o.guid "
                                               "WHERE o.server=? AND s.how='public' ORDER BY o.epoch DESC LIMIT 300", (server,)):
            if guid not in out and not self.has(server, guid):
                g = json.loads(gzip.decompress(line))
                out[guid] = {**{k: g.get(k) for k in ("id", "epoch", "playlist", "map", "score")}, "by": engine.user_view(uid)["name"],
                             "players": [[p["name"], p["team"]] for p in g.get("players", [])]}
        return list(out.values())

    def names(self, server, uid):
        """In-game names this player said are theirs. Only used to find them in their own uploads."""
        return [r[0] for r in self.db.execute("SELECT name FROM called WHERE server=? AND user_id=?", (server, uid))]

    def remember(self, server, uid, name):
        self.db.execute("INSERT OR IGNORE INTO called VALUES(?,?,?)", (server, uid, name))

    def _rank(self, server, uid, guid, line):
        """Put a player's own game on the ranked leaderboard's list. Anything that isn't ranked gets an empty line, so it isn't looked at again."""
        entry = ranked_entry(json.loads(line), uid)
        self.db.execute("INSERT OR REPLACE INTO ranked VALUES(?,?,?,?)", (server, uid, guid, json.dumps(entry, separators=(",", ":")) if entry else ""))

    def _save_own(self, server, uid, guid, answer, frames):
        line = answer["rows"][uid]  # missing when the player isn't in the game after all
        summary = answer["summary"]
        for p in json.loads(summary).get("players", []) if '"Unnamed (' in summary else []:
            if p["id"].startswith("guest:") and p["name"] == library.unnamed(p["id"]):
                old, new = json.dumps(p["name"]), json.dumps(self._seen_as(server, uid, p["id"]))
                summary, line = summary.replace(old, new), line.replace(old, new)
        squeeze = lambda text: gzip.compress(text.encode(), 6)
        self.db.execute("INSERT OR REPLACE INTO own VALUES(?,?,?,?,?,?,?)", (server, guid, uid, answer["epoch"], squeeze(line), squeeze(summary), frames))
        self._rank(server, uid, guid, line)
        self._make_room(server, guid)

    async def _step_own(self, engines):
        """Read the next of the players' own games. 6mans games go first, so this only runs when none is ready.
        Players take turns, and someone who sends a lot at once waits when the server is short of speed (see Burst)."""
        left, notes = self.burst.left(), []
        for note in self.waiting.glob("own-*.json"):
            job = json.loads(note.read_text(encoding="utf-8"))
            notes.append((self.served.get((job["server"], job["own"]), 0), note.stat().st_mtime, note, job))
        for last, _, note, job in sorted(notes, key=lambda n: n[:2]):
            if left < (Burst.KEEP if self.clock() - last < 300 else Burst.ONE):
                return False
            copy = note.with_suffix(".replay")
            server, uid, engine = job["server"], job["own"], engines.get(job["server"])
            job["tries"] += 1
            note.write_text(json.dumps(job), encoding="utf-8")
            if not engine or job["tries"] > TRIES or not copy.exists():
                self.failed[server, uid] = self.failed.get((server, uid), 0) + 1
                open_to_all = self.sharing(server, uid).get(job["guid"]) == "public"
                self.share(server, uid, job["guid"], "me")
                self._drop(note, copy)
                log.warning("Gave up on a game %s added.", uid)
                if self.news:
                    self.news.failed("A game was added, but its 3D view and stats couldn't be made.", engine.user_view(uid)["name"] if open_to_all and engine else "")
                continue
            job["rows"][0]["called"] = engine.user_view(uid)["name"]
            self.served[server, uid] = self.clock()
            try:
                answer, frames, lessons = await asyncio.to_thread(self._read, {**job, "replay": str(copy), "model": str(self.model), "match": None, "queue": None})
                self._save_own(server, uid, job["guid"], answer, frames)
            except Exception as e:
                log.warning("Couldn't read a player's own game in full: %s", str(e)[:300])
                return True
            self._learn_from(job["guid"], lessons)
            self._drop(note, copy)
            return True
        return False

    def _learn_from(self, guid, lessons):
        if lessons:
            (self.lessons / f"{guid}.npz").write_bytes(lessons)
            for old in sorted(self.lessons.glob("*.npz"), key=lambda f: f.stat().st_mtime)[:-LESSONS]:
                old.unlink(missing_ok=True)

    def has(self, server, guid):
        return bool(self.db.execute("SELECT 1 FROM games WHERE server=? AND guid=?", (server, guid)).fetchone())

    @staticmethod
    def match_of(engine, guid):
        """The match a game counts towards, if it does."""
        mark = f"replay:{guid}"
        for m in engine._all("SELECT id, queue_id, data FROM matches WHERE instr(data, ?)", json.dumps(mark)):
            if any(g.get("picture") == mark for g in json.loads(m["data"]).get("games", [])):
                return m

    async def step(self, engines):
        """Read the next replay whose game counts. engines: {server id: engine}. Returns whether there may be more to do."""
        now = self.clock()
        if now - self.swept > 3600:
            self.swept = now
            self.sweep(engines)
        for note in sorted(self.waiting.glob("*.json"), key=lambda f: f.stat().st_mtime):
            if note.name.startswith("own-"):
                continue
            job, copy = json.loads(note.read_text(encoding="utf-8")), note.with_suffix(".replay")
            found = next(((s, e, m) for s, e in engines.items() if (m := self.match_of(e, job["guid"]))), None)
            if not found:
                if now - note.stat().st_mtime > WAIT:
                    self._drop(note, copy)
                continue
            server, engine, m = found
            job["tries"] += 1
            note.write_text(json.dumps(job), encoding="utf-8")  # saved first, in case reading it takes the server down
            if job["tries"] > TRIES or not copy.exists():
                log.warning("Gave up on the 3D view of a game from match #%s.", m["id"])
                if self.news:
                    self.news.failed(f"The 3D view of a game from match #{m['id']} couldn't be made.")
                self._drop(note, copy)
                continue
            for r in job["rows"]:
                r["called"] = engine.user_view(r["id"])["name"] if r["id"] else ""
            queue = engine._one("SELECT name FROM queues WHERE id=?", m["queue_id"])["name"]
            self.reading = server, m["id"]
            try:
                answer, frames, lessons = await asyncio.to_thread(self._read, {**job, "replay": str(copy), "model": str(self.model), "match": m["id"], "queue": queue})
            except Exception as e:
                log.warning("Couldn't read a game from match #%s in full: %s", m["id"], str(e)[:300])
                return True
            finally:
                self.reading = None
            self._save(server, m["id"], job["guid"], answer, frames)
            self._learn_from(job["guid"], lessons)
            self._drop(note, copy)
            for tell in engine.listeners:  # open pages show the new button by themselves
                tell("match", m["id"])
            return True
        return await self._step_own(engines)

    @staticmethod
    def _drop(note, copy):
        copy.unlink(missing_ok=True)
        note.unlink(missing_ok=True)

    @staticmethod
    def _read(job):
        with costly("Reading a replay in full"), tempfile.TemporaryDirectory() as out:
            path = Path(out) / "job.json"
            path.write_text(json.dumps({**job, "out": out}), encoding="utf-8")
            Lab._run(worker_path(), path, SLOWEST)
            found = Path(out) / "lessons.npz"
            return json.loads((Path(out) / "answer.json").read_text(encoding="utf-8")), (Path(out) / "frames").read_bytes(), found.read_bytes() if found.exists() else None

    @staticmethod
    def _run(script, arg, longest):
        """In a process of its own, so the memory comes back. It doesn't get the bot's secrets."""
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "LANG", "PYTHONPATH", "MALLOC_ARENA_MAX")}
        env["OPENBLAS_NUM_THREADS"] = "1"  # numpy sets memory aside for each thread
        ran = subprocess.run([sys.executable, str(script), str(arg)], capture_output=True, timeout=longest, env=env)
        if ran.returncode:
            raise RuntimeError(f"stopped with {ran.returncode}. {ran.stderr[-250:].decode(errors='replace')}")
        return ran.stdout.decode(errors="replace").strip()

    # ---------- learning from new games ----------
    def ready_to_learn(self, engines):
        """Enough new games, not tried lately, and nobody is queued or playing."""
        try:
            last = json.loads((self.folder / "learned.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            last = {"at": 0, "newest": 0}
        new = [f for f in self.lessons.glob("*.npz") if f.stat().st_mtime > last["newest"]]
        if self.clock() - last["at"] < LEARN_EVERY or len(new) < LEARN_FROM or self.burst.left() < Burst.LEARN:
            return False
        return not any(e._one("SELECT 1 FROM entries LIMIT 1") or e.active_matches() for e in engines.values())

    async def learn(self):
        """Train new models on every game so far. learn.py only puts them to use if they do better on games it kept apart."""
        newest = max((f.stat().st_mtime for f in self.lessons.glob("*.npz")), default=0)
        (self.folder / "learned.json").write_text(json.dumps({"at": self.clock(), "newest": newest}), encoding="utf-8")  # first, in case it fails each time

        def train():
            with costly("Training on new games"):
                return self._run(HERE / "learn.py", self.folder, 900)
        log.info("Training on new games: %s", await asyncio.to_thread(train))

    def made(self):
        """What the models in use learned from, for the page that explains them."""
        for path in (self.model, HERE / "threat_model.json"):
            try:
                return json.loads(path.read_text(encoding="utf-8"))["made"]
            except (OSError, ValueError, KeyError):
                continue

    def _save(self, server, mid, guid, answer, frames):
        squeeze = lambda text: gzip.compress(text.encode(), 6)
        with self.db:
            self.db.execute("BEGIN")
            self.db.execute("DELETE FROM lines WHERE server=? AND guid=?", (server, guid))
            self.db.execute("INSERT OR REPLACE INTO games VALUES(?,?,?,?,?,?,?,?)",
                            (server, guid, mid, answer["epoch"], squeeze(answer["summary"]), squeeze(answer["slim"]), frames, answer["board"]))
            self.db.executemany("INSERT INTO lines VALUES(?,?,?,?,?)",
                                [(server, guid, uid, answer["epoch"], squeeze(line)) for uid, line in answer["rows"].items()])
            self.db.executemany("INSERT OR REPLACE INTO marks VALUES(?,?,?)", [(server, m, uid) for m, uid in answer.get("marks", {}).items()])
        self._make_room(server, guid)

    def _make_room(self, server, guid):
        """Players' own games go first, from whoever keeps the most. They never push out a 6mans game."""
        while self.size() > self.budget:
            most = self.db.execute("SELECT server, user_id FROM own GROUP BY server, user_id ORDER BY SUM(LENGTH(frames)) DESC LIMIT 1").fetchone()
            if most:
                self.drop_own(*most, self.db.execute("SELECT guid FROM own WHERE server=? AND user_id=? ORDER BY epoch LIMIT 1", most).fetchone()[0])
                continue
            old = self.db.execute("SELECT server, guid FROM games WHERE NOT (server=? AND guid=?) ORDER BY epoch LIMIT 1", (server, guid)).fetchone()
            if not old:
                break
            self._remove(*old)

    def _remove(self, server, guid):
        with self.db:
            self.db.execute("BEGIN")
            for table in ("games", "lines"):
                self.db.execute(f"DELETE FROM {table} WHERE server=? AND guid=?", (server, guid))

    def size(self):
        pages, free, each = (self.db.execute(f"PRAGMA {x}").fetchone()[0] for x in ("page_count", "freelist_count", "page_size"))
        return (pages - free) * each

    def sweep(self, engines):
        """Forget games that staff took back."""
        for server, guid in self.db.execute("SELECT server, guid FROM games").fetchall():
            if server in engines and not self.match_of(engines[server], guid):
                self._remove(server, guid)
                (self.lessons / f"{guid}.npz").unlink(missing_ok=True)

    async def work(self, engines):
        """Runs for as long as the site does. engines() gives {server id: engine}."""
        while True:
            try:
                more = await self.step(engines())
                if not more and self.unlifted:
                    self._lift_next()
                elif not more and self.ready_to_learn(engines()):
                    await self.learn()
            except Exception:
                log.exception("Replay Copilot's work failed")
                more = False
            await asyncio.sleep(1 if more else 5)

    # ---------- what the pages ask for ----------
    @staticmethod
    def counted(engine, mids):
        """{(match, guid): game number} for games that still count. Staff can take one back."""
        out = {}
        for m in engine._all("SELECT id, data FROM matches WHERE id IN (SELECT value FROM json_each(?))", json.dumps(sorted(set(mids)))):
            for n, g in enumerate(json.loads(m["data"]).get("games", []), 1):
                out[m["id"], g.get("picture", "").removeprefix("replay:")] = n
        return out

    def _list(self, engine, rows, at=0):
        """Drops the rows whose game doesn't count any more. The first two columns are the match and the guid."""
        good = self.counted(engine, [r[0] for r in rows])
        return [r for r in rows if (r[0], r[1]) in good], good

    def library(self, server, engine, user):
        rows = self.db.execute("SELECT g.match_id, g.guid, l.line FROM lines l JOIN games g ON g.server=l.server AND g.guid=l.guid "
                               "WHERE l.server=? AND l.user_id=? ORDER BY l.epoch DESC LIMIT 1000", (server, user["id"])).fetchall()
        rows, _ = self._list(engine, rows)
        seen = {r[1] for r in rows}
        mine = self.db.execute("SELECT epoch, guid, line FROM own WHERE server=? AND user_id=? ORDER BY epoch DESC LIMIT 1000", (server, user["id"])).fetchall()
        if mine:
            when = dict(self.db.execute("SELECT guid, epoch FROM lines WHERE server=? AND user_id=?", (server, user["id"])))
            rows = sorted([(when[r[1]], r[1], r[2]) for r in rows] + [r for r in mine if r[1] not in seen], key=lambda r: -r[0])
        me = f"discord:{user['id']}"
        return self._joined({"me": me, "top": [{"id": me, "name": user["name"], "games": len(rows)}], "errors": [], "hidden": 0, "shared": self.sharing(server, user["id"]),
                             **self._extras(server, user["id"], [r[1] for r in rows])}, rows)

    @staticmethod
    def _joined(head, rows):
        """A function that adds the stored games to `head`. It takes a moment with many games, so it's run in a thread."""
        return lambda: json.dumps(head)[:-1] + ',"games":[' + ",".join(gzip.decompress(r[2]).decode() for r in rows) + "]}"

    def driving(self, server, engine, user, most=3):
        """Where this player drove, for the 3D season page: what to work out in a thread, and how to keep it. Every game is read
        once, a few per call as the server is small; the answer says how many are left."""
        uid, me = user["id"], f"discord:{user['id']}"
        text, known = self.library(server, engine, user), dict(self.db.execute("SELECT guid, data FROM heat WHERE server=? AND user_id=?", (server, uid)))

        def wanted():
            games = [g for g in json.loads(text())["games"] if g.get("team") is not None and g["mode"] == "Soccar" and g["size"] <= 3 and not g.get("live")]
            return games, [g for g in games if g["id"] not in known]

        def work(games, blobs):
            new = {i: json.dumps(library.driven(blob, me, side)) for i, side, blob in blobs}
            known.update(new)
            out = [(None if g["winner"] is None else g["winner"] == g["team"], json.loads(known[g["id"]])) for g in games if g["id"] in known]
            return {**library.season(out), "left": sum(g["id"] not in known for g in games)}, new

        def fetch(todo):
            return [(g["id"], g["team"], blob) for g in todo[:most] if (blob := self.game(server, engine, g["id"], "frames", uid))]

        def keep(new):
            self.db.executemany("INSERT OR REPLACE INTO heat VALUES(?,?,?,?)", [(server, uid, i, d) for i, d in new.items()])
            self.db.commit()
        return wanted, fetch, work, keep

    def board(self, server, engine):
        """Everyone's numbers from each game, for the leaderboard and the records. The page adds them up."""
        rows, _ = self._list(engine, self.db.execute("SELECT match_id, guid, board FROM games WHERE server=? ORDER BY epoch DESC LIMIT 1000", (server,)).fetchall())
        text = ",".join(r[2] for r in rows)
        people = {i: [v["name"], v["avatar"]] for i in set(re.findall(r'\["(\d+)",', text)) for v in (engine.user_view(i),)}
        return lambda: json.dumps({"keys": KEYS, "people": people})[:-1] + f',"games":[{text}]}}'

    def ranked(self, server, engine):
        """The same for ranked games. Only ones a player made public, and it never touches 6mans MMR or stats."""
        text = ",".join(r[0] for r in self.db.execute("SELECT r.row FROM ranked r JOIN own o ON o.server=r.server AND o.user_id=r.user_id AND o.guid=r.guid "
            "JOIN shared s ON s.server=r.server AND s.user_id=r.user_id AND s.guid=r.guid WHERE r.server=? AND s.how='public' AND r.row!='' ORDER BY o.epoch DESC LIMIT 5000", (server,)))
        people = {i: [v["name"], v["avatar"]] for i in set(re.findall(r'\[\["(\d+)",', text)) for v in (engine.user_view(i),)}
        return lambda: json.dumps({"keys": KEYS, "people": people})[:-1] + f',"games":[{text}]}}'

    def series(self, server, engine):
        """Every match with a game to watch, newest first."""
        rows, _ = self._list(engine, self.db.execute("SELECT match_id, guid, epoch FROM games WHERE server=? ORDER BY epoch DESC LIMIT 1000", (server,)).fetchall())
        out = {}
        for mid, _, epoch in rows:
            out.setdefault(mid, {"id": mid, "n": 0, "created": epoch})["n"] += 1
        names = {m["id"]: m["name"] for m in engine._all("SELECT m.id, q.name FROM matches m JOIN queues q ON q.id=m.queue_id "
                                                         "WHERE m.id IN (SELECT value FROM json_each(?))", json.dumps(list(out)))}
        return [{**s, "name": f"{names[s['id']]} #{s['id']}"} for s in out.values()]

    def one_series(self, server, engine, mid):
        rows, _ = self._list(engine, self.db.execute("SELECT match_id, guid, slim FROM games WHERE server=? AND match_id=? ORDER BY epoch", (server, mid)).fetchall())
        name = engine._one("SELECT q.name FROM matches m JOIN queues q ON q.id=m.queue_id WHERE m.id=?", mid) if rows else None
        if not name:
            return None
        return self._joined({"id": mid, "name": f"{name['name']} #{mid}"}, rows)

    def watchable(self, server, engine, mid):
        """For the match page: which of its games can be opened, by game number."""
        rows, good = self._list(engine, self.db.execute("SELECT match_id, guid FROM games WHERE server=? AND match_id=?", (server, mid)).fetchall())
        waiting = {f.stem for f in self.waiting.glob("*.json")}
        return {"games": {good[r]: r[1] for r in rows}, "reading": sorted(n for (_, guid), n in self.counted(engine, [mid]).items() if guid in waiting)}

    # ---------- games a player typed in: only they see them, and nothing else counts them ----------
    def typed(self, server, uid):
        rows = self.db.execute("SELECT id, epoch, data FROM typed WHERE server=? AND user_id=? ORDER BY id DESC", (server, uid))
        return [{"id": i, "epoch": epoch, **json.loads(data)} for i, epoch, data in rows]

    def type_in(self, server, uid, game):
        with self.db:
            self.db.execute("BEGIN")
            self.db.execute("INSERT INTO typed(server, user_id, epoch, data) VALUES(?,?,?,?)", (server, uid, int(self.clock()), json.dumps(game)))
            self.db.execute("DELETE FROM typed WHERE server=? AND user_id=? AND id NOT IN (SELECT id FROM typed WHERE server=? AND user_id=? ORDER BY id DESC LIMIT ?)",
                            (server, uid, server, uid, TYPED))

    def untype(self, server, uid, game):
        self.db.execute("DELETE FROM typed WHERE id=? AND server=? AND user_id=?", (game, server, uid))

    # ---------- the coach app sending replays: one key per player, and only its fingerprint is kept ----------
    def joined(self, server, uid):
        """Whether this person opted in to the beta."""
        return bool(self.db.execute("SELECT 1 FROM beta WHERE server=? AND user_id=?", (server, str(uid))).fetchone())

    def join(self, server, uid, on=True):
        if on:
            self.db.execute("INSERT OR IGNORE INTO beta VALUES(?,?,?)", (server, str(uid), int(self.clock())))
        else:
            self.db.execute("DELETE FROM beta WHERE server=? AND user_id=?", (server, str(uid)))

    def app_key(self, server, uid):
        """A new key. The one before it stops working."""
        key = secrets.token_urlsafe(32)
        self.db.execute("INSERT OR REPLACE INTO apps VALUES(?,?,?,?)", (server, uid, hashlib.sha256(key.encode()).hexdigest(), int(self.clock())))
        return key

    def app_user(self, server, key):
        row = self.db.execute("SELECT user_id FROM apps WHERE server=? AND hash=?", (server, hashlib.sha256(key.encode()).hexdigest())).fetchone()
        return row and row[0]

    def app_linked(self, server, uid):
        """0: no key yet. 1: a key was made, but no app has used it. 2: an app opened it, and may still be asking the player. 3: an app uses it."""
        row = self.db.execute("SELECT COALESCE(s.step, 1) FROM apps a LEFT JOIN app_steps s ON s.hash=a.hash WHERE a.server=? AND a.user_id=?", (server, uid)).fetchone()
        return row[0] if row else 0

    def app_step(self, key, step):
        """Note how far connecting got. Opening it again after a while means the app kept it."""
        mark, now = hashlib.sha256(key.encode()).hexdigest(), int(self.clock())
        was = self.db.execute("SELECT step, at FROM app_steps WHERE hash=?", (mark,)).fetchone()
        if was and step == 2 and now - was[1] > 240:
            step = 3
        if not was or step > was[0]:
            self.db.execute("INSERT OR REPLACE INTO app_steps VALUES(?,?,?)", (mark, step, now))
            self.db.execute("DELETE FROM app_steps WHERE hash NOT IN (SELECT hash FROM apps)")

    def app_forget(self, server, uid):
        self.db.execute("DELETE FROM apps WHERE server=? AND user_id=?", (server, uid))

    # ---------- Rocket League ranks, sent by the staff PC that looks them up ----------
    def marks(self, server):
        """Fingerprints of the accounts seen in replays, so the PC only sends ranks that belong to somebody here."""
        return [r[0] for r in self.db.execute("SELECT mark FROM marks WHERE server=?", (server,))]

    def set_real(self, server, ranks):
        """ranks: {fingerprint: {"1", "2" or "3" a side: [tier, division, MMR, when it was seen]}}. Returns how many were kept."""
        here = set(self.marks(server))
        good = [(server, m, json.dumps(r)) for m, r in ranks.items() if m in here and r]
        with self.db:
            self.db.execute("BEGIN")
            self.db.executemany("INSERT OR REPLACE INTO real VALUES(?,?,?)", good)
        return len(good)

    def real(self, server):
        """{user: {"1", "2" or "3": [tier, division, MMR, when, [next tier, wins to it]]}}. Someone with two accounts gets the one seen last."""
        out = {}
        for uid, data in self.db.execute("SELECT m.user_id, r.data FROM real r JOIN marks m ON m.server=r.server AND m.mark=r.mark WHERE r.server=?", (server,)):
            mine = out.setdefault(uid, {})
            for k, r in json.loads(data).items():
                if k not in mine or r[3] > mine[k][3]:
                    mine[k] = [*r, tiers.to_next(r, tiers.STARTS[k])]
        return out

    def set_real_games(self, server, games):
        """games: {fingerprint: {match: [team size, rank before or nothing, rank after]}}. Only for players here, and matches they have here."""
        here = {}
        for mark, uid in self.db.execute("SELECT mark, user_id FROM marks WHERE server=?", (server,)):
            here[mark] = uid
        theirs = {(u, g) for u, g in self.db.execute("SELECT user_id, guid FROM lines WHERE server=? UNION SELECT user_id, guid FROM own WHERE server=?", (server, server))}
        good = [(server, m, g, json.dumps(d[1:])) for m, gs in games.items() if m in here for g, d in gs.items() if (here[m], g) in theirs]
        had = {(r[0], r[1]): r[2] for r in self.db.execute("SELECT mark, guid, data FROM real_games WHERE server=?", (server,))}
        with self.db:
            self.db.execute("BEGIN")
            self.db.executemany("INSERT OR REPLACE INTO real_games VALUES(?,?,?,?)", [x for x in good if had.get((x[1], x[2])) != x[3]])

    def set_match_ranks(self, server, uid, games):
        """Everyone's rank in ranked matches this player sent, from their own match history.
        games: {match: {fingerprint: (ID for a player nobody here knows, rank before or nothing, rank after, whether it's them)}}.
        Only for matches they have here. Returns those matches."""
        here, mine = dict(self.db.execute("SELECT mark, user_id FROM marks WHERE server=?", (server,))), self.places(server, uid)
        good = {g: m for g, m in games.items() if g in mine}
        rows = []
        for g, m in good.items():
            out = {}
            for mark, (guest, before, after, me) in m.items():
                rank = {"list": 1, "before": before, "after": after}
                out[f"guest:{guest}"] = rank
                if me or mark in here:
                    out[f"discord:{uid if me else here[mark]}"] = rank
            rows.append((server, g, json.dumps(out, separators=(",", ":"))))
        with self.db:
            self.db.execute("BEGIN")
            self.db.executemany("INSERT OR REPLACE INTO match_ranks VALUES(?,?,?)", rows)
            self.db.execute("DELETE FROM match_ranks WHERE server=? AND guid NOT IN (SELECT guid FROM games WHERE server=? UNION SELECT guid FROM own WHERE server=?)", (server, server, server))
        return list(good)

    def match_ranks(self, server, guid):
        row = self.db.execute("SELECT data FROM match_ranks WHERE server=? AND guid=?", (server, guid)).fetchone()
        return json.loads(row[0]) if row else {}

    def places(self, server, uid):
        """{match: its number here, or 0 for a game they added themselves}, for everything this player can open."""
        out = {g: 0 for g, in self.db.execute("SELECT guid FROM own WHERE server=? AND user_id=?", (server, uid))}
        return out | {g: n or 0 for g, n in self.db.execute("SELECT g.guid, g.match_id FROM lines l JOIN games g ON g.server=l.server AND g.guid=l.guid WHERE l.server=? AND l.user_id=?", (server, uid))}

    def set_ball(self, server, links):
        """links: {match: its ID on ballchasing}. Only for matches that are here."""
        here = {r[0] for r in self.db.execute("SELECT guid FROM games WHERE server=? UNION SELECT guid FROM own WHERE server=?", (server, server))}
        had = dict(self.db.execute("SELECT guid, id FROM ball WHERE server=?", (server,)))
        with self.db:
            self.db.execute("BEGIN")
            self.db.executemany("INSERT OR REPLACE INTO ball VALUES(?,?,?)", [(server, g, b) for g, b in links.items() if g in here and had.get(g) != b])

    def ball(self, server, guid):
        found = self.db.execute("SELECT id FROM ball WHERE server=? AND guid=?", (server, guid)).fetchone()
        return found and found[0]

    def _moves(self, server, uid):
        """{match: [rank before or nothing, rank after]} for one player, from their own app or the staff PC."""
        key, out = f"discord:{uid}", {}
        for guid, data in self.db.execute("SELECT guid, data FROM match_ranks WHERE server=? AND instr(data, ?)", (server, f'"{key}"')):
            rank = json.loads(data).get(key)
            if rank and rank["after"]:
                out[guid] = [rank["before"], rank["after"]]
        for guid, data in self.db.execute("SELECT r.guid, r.data FROM real_games r JOIN marks m ON m.server=r.server AND m.mark=r.mark WHERE r.server=? AND m.user_id=?", (server, uid)):
            out[guid] = json.loads(data)
        return out

    def climbs(self, server, uid, viewer):
        """A player's MMR through their ranked matches: [[when, playlist, before, after, match]]. Others only get the matches that player made public."""
        moves = self._moves(server, uid)
        rows = self.db.execute("SELECT r.guid, r.row, o.epoch FROM ranked r JOIN own o ON o.server=r.server AND o.user_id=r.user_id AND o.guid=r.guid "
            "LEFT JOIN shared s ON s.server=r.server AND s.user_id=r.user_id AND s.guid=r.guid WHERE r.server=? AND r.user_id=? AND r.row!='' AND (?=r.user_id OR s.how='public') ORDER BY o.epoch", (server, uid, viewer))
        return {"games": [[epoch, f"Ranked {json.loads(row)['l']}", *moves[guid], guid] for guid, row, epoch in rows if guid in moves]}

    def _extras(self, server, uid, guids):
        """What your ranked matches did to your rank, and where your matches are on ballchasing."""
        mine, links = set(guids), dict(self.db.execute("SELECT guid, id FROM ball WHERE server=?", (server,)))
        return {"mmr": {g: d for g, d in self._moves(server, uid).items() if g in mine}, "ball": {g: b for g, b in links.items() if g in mine}}

    def real_forget(self, server):
        self.db.execute("DELETE FROM real_games WHERE server=?", (server,))
        self.app_forget_all(f"{server}:ranks")
        self.db.execute("DELETE FROM real WHERE server=?", (server,))

    def app_forget_all(self, server):
        self.db.execute("DELETE FROM apps WHERE server=?", (server,))

    def game(self, server, engine, guid, part, uid=None):
        """A game's summary or frames, both kept gzipped. Someone's own game only opens for them, unless they shared it."""
        part = "frames" if part == "frames" else "summary"
        row = self.db.execute(f"SELECT match_id, guid, {part} FROM games WHERE server=? AND guid=?", (server, guid)).fetchone()
        if row and self._list(engine, [row])[0]:
            return row[2]
        own = self.db.execute(f"SELECT {part} FROM own WHERE server=? AND guid=? AND (user_id=? OR EXISTS(SELECT 1 FROM shared s WHERE s.server=own.server AND s.guid=own.guid AND s.user_id=own.user_id)) LIMIT 1", (server, guid, uid)).fetchone()
        return own and own[0]
