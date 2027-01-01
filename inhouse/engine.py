"""Queue and match state machine.

Everything the bot and the portal can do goes through Engine, so both always
agree. All methods are synchronous and run on the event loop thread, which
makes each one atomic. Listeners hear about changes only after they commit.

Match phases: ready -> teamvote -> draft -> mapvote -> gather -> live -> done | cancelled
(phases a queue doesn't use are skipped). In "gather" the match waits for its
players to be in voice, in any channel; the bot reports who is.
"""
import json
import logging
import random
import secrets
import sqlite3
import time
from contextlib import contextmanager

from .autoroles import AutoRoles
from .card import signature
from .corrections import Corrections, Games
from .insights import Insights
from .ladders import Ladders
from .rating import (DEFAULT_RANKS, OLD_RANKS, SCALE, SIGMA_RESET, SIGMA_START, balance, rank_for, shuffle_teams,
                     settled, team_skill, update)

from .rules import ACTIVE, TEAMS, TIE, QueueError

log = logging.getLogger("inhouse.engine")

TEAM_MODES = ("balanced", "random", "captains", "vote")
MMR_MODES = ("on", "off", "vote")
MAP_MODES = ("none", "random", "vote")
REMATCH_WINDOW = 1800
MVP_WINDOW = 86400
RESULT_WINDOW = 300  # from the first vote on who won until the most votes wins
DODGE_WINDOW = 7 * 86400
SUB_WAIT = 300  # how long a match waits for a sub when someone dodges and nobody's queueing
INVITE_WINDOW = 600
PARTY_LIFE = 6 * 3600  # since the party last changed or queued, so nobody is pulled in days later
PARTY_MAX = 4

DEFAULTS = {
    "team_size": 5,
    "team_mode": "balanced",
    "mmr_mode": "on",
    "map_mode": "none",
    "maps": [],
    "ready_seconds": 300,
    "vote_seconds": 45,
    "best_of": 3,
    "gather_seconds": 600,
    "start_mmr": 600,
    "mmr_change": 9,
    "top_weight": 25,
    "placements": 10,
    "mmr_floor": 0,
    "allow_tie": False,
    "report_mode": "players",
    "dodge_limit": 3,
    "dodge_ban_seconds": 3600,
    "queue_reset_seconds": 3600,
    "match_timeout_seconds": 3600,
    "temp_channels": True,
    "results_channel_id": "",
    "lobby_channel_id": "",
    "return_channel_id": "",
    "locked": False,
    "lobby_details": True,
    "ping_role_id": "",
    "ping_channel_id": "",  # where that role is pinged; empty means the join channel
    "ping_left": 0,
    "mmr_static": False,
    "mmr_variance": 0,
    "required_roles": [],
    "scoreboards": False,
    "scoreboard_votes": 0,
    "scoreboard_hint": "",
    "replays": True,
    "streaks": True,
}
CARD_GAMES = 3  # games with replays before someone gets a consistency rating
HOT = 3  # wins in a row before the bot talks about a streak
LIMITS = {
    "team_size": (1, 8), "ready_seconds": (0, 3600), "vote_seconds": (10, 600),
    "best_of": (1, 7), "gather_seconds": (30, 7200),
    "start_mmr": (0, 100000), "mmr_change": (1, 200), "top_weight": (0, 100), "placements": (0, 50),
    "mmr_floor": (-100000, 100000), "dodge_limit": (1, 20), "dodge_ban_seconds": (0, 2592000),
    "queue_reset_seconds": (60, 604800), "match_timeout_seconds": (300, 604800),
    "ping_left": (0, 15), "mmr_variance": (0, 100000),
    "scoreboard_votes": (0, 16),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, avatar TEXT NOT NULL DEFAULT '',
  banned_until REAL NOT NULL DEFAULT 0, ban_reason TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS queues(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, config TEXT NOT NULL,
  season INTEGER NOT NULL DEFAULT 1, archived INTEGER NOT NULL DEFAULT 0,
  changed_at REAL NOT NULL DEFAULT 0,
  channel_id TEXT NOT NULL DEFAULT '', message_id TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS entries(
  id INTEGER PRIMARY KEY, queue_id INTEGER NOT NULL, user_id TEXT NOT NULL,
  joined_at REAL NOT NULL, priority INTEGER NOT NULL DEFAULT 0,
  UNIQUE(queue_id, user_id));
CREATE TABLE IF NOT EXISTS matches(
  id INTEGER PRIMARY KEY, queue_id INTEGER NOT NULL, season INTEGER NOT NULL,
  phase TEXT NOT NULL, config TEXT NOT NULL, data TEXT NOT NULL DEFAULT '{}',
  map TEXT NOT NULL DEFAULT '', winner INTEGER, created_at REAL NOT NULL,
  finished_at REAL, deadline REAL, discord TEXT NOT NULL DEFAULT '{}',
  closed INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS match_players(
  match_id INTEGER NOT NULL, user_id TEXT NOT NULL, team INTEGER,
  slot INTEGER NOT NULL DEFAULT 0, ready INTEGER NOT NULL DEFAULT 0,
  before REAL, sigma_before REAL, after REAL, sigma_after REAL, PRIMARY KEY(match_id, user_id));
CREATE INDEX IF NOT EXISTS match_players_user ON match_players(user_id);
CREATE TABLE IF NOT EXISTS dodges(
  id INTEGER PRIMARY KEY, user_id TEXT NOT NULL, match_id INTEGER NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS votes(
  match_id INTEGER NOT NULL, kind TEXT NOT NULL, user_id TEXT NOT NULL,
  choice TEXT NOT NULL, PRIMARY KEY(match_id, kind, user_id));
CREATE TABLE IF NOT EXISTS ratings(
  queue_id INTEGER NOT NULL, season INTEGER NOT NULL, user_id TEXT NOT NULL,
  mmr REAL NOT NULL, sigma REAL NOT NULL, peak REAL NOT NULL, wins INTEGER NOT NULL DEFAULT 0,
  losses INTEGER NOT NULL DEFAULT 0, ties INTEGER NOT NULL DEFAULT 0,
  streak INTEGER NOT NULL DEFAULT 0, best_streak INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(queue_id, season, user_id));
CREATE TABLE IF NOT EXISTS imported(
  queue_id INTEGER NOT NULL, season INTEGER NOT NULL, user_id TEXT NOT NULL,
  wins INTEGER NOT NULL, losses INTEGER NOT NULL, ties INTEGER NOT NULL,
  streak INTEGER NOT NULL, best_streak INTEGER NOT NULL, peak REAL NOT NULL,
  PRIMARY KEY(queue_id, season, user_id));
CREATE TABLE IF NOT EXISTS ranks(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, min_mmr REAL NOT NULL,
  min_duel REAL NOT NULL, color TEXT NOT NULL, role_id TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS parties(user_id TEXT PRIMARY KEY, party INTEGER NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS invites(
  sender TEXT NOT NULL, target TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(sender, target));
CREATE TABLE IF NOT EXISTS igns(user_id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS transcripts(match_id INTEGER PRIMARY KEY, messages TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS transcript_images(
  match_id INTEGER NOT NULL, id TEXT NOT NULL, type TEXT NOT NULL, data BLOB NOT NULL, PRIMARY KEY(match_id, id));
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS edits(
  queue_id INTEGER NOT NULL, season INTEGER NOT NULL, user_id TEXT NOT NULL, data TEXT NOT NULL,
  PRIMARY KEY(queue_id, season, user_id));
CREATE TABLE IF NOT EXISTS game_stats(
  match_id INTEGER NOT NULL, game INTEGER NOT NULL, user_id TEXT NOT NULL, score INTEGER NOT NULL, goals INTEGER NOT NULL,
  assists INTEGER NOT NULL, saves INTEGER NOT NULL, shots INTEGER NOT NULL, PRIMARY KEY(match_id, game, user_id));
CREATE TABLE IF NOT EXISTS ladders(id INTEGER PRIMARY KEY, name TEXT NOT NULL, season INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS auto_roles(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, role_id TEXT NOT NULL, queue_id INTEGER NOT NULL DEFAULT 0,
  first INTEGER NOT NULL DEFAULT 0, last INTEGER NOT NULL DEFAULT 0, UNIQUE(kind, role_id, queue_id));
CREATE TABLE IF NOT EXISTS role_holders(role_id TEXT NOT NULL, user_id TEXT NOT NULL, PRIMARY KEY(role_id, user_id));
CREATE TABLE IF NOT EXISTS nicknames(user_id TEXT PRIMARY KEY, original TEXT, shown TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY, at REAL NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL);
"""

def clean_config(raw: dict, base: dict | None = None) -> dict:
    cfg = {**DEFAULTS, **(base or {})}
    for key, value in raw.items():
        if key not in DEFAULTS:
            raise QueueError(f"Unknown setting: {key}")
        if key in LIMITS:
            try:
                value = int(value)
            except (TypeError, ValueError):
                raise QueueError(f"{key} must be a whole number.") from None
            low, high = LIMITS[key]
            if not low <= value <= high:
                raise QueueError(f"{key} must be between {low} and {high}.")
        elif isinstance(DEFAULTS[key], bool):
            if not isinstance(value, bool):
                raise QueueError(f"{key} must be true or false.")
        elif key == "maps":
            if not isinstance(value, list):
                raise QueueError("maps must be a list.")
            value = list(dict.fromkeys(str(m).strip()[:60] for m in value if str(m).strip()))[:50]
        elif key == "required_roles":
            if not isinstance(value, list) or not all(str(r).isdigit() for r in value):
                raise QueueError("Required roles must be a list of role IDs.")
            value = list(dict.fromkeys(map(str, value)))[:20]
        else:
            value = str(value)[:1500]
        cfg[key] = value
    for key, allowed in (("team_mode", TEAM_MODES), ("map_mode", MAP_MODES), ("mmr_mode", MMR_MODES),
                         ("report_mode", ("players", "staff"))):
        if cfg[key] not in allowed:
            raise QueueError(f"{key} must be one of: {', '.join(allowed)}.")
    if 0 < cfg["mmr_variance"] < 50:
        raise QueueError("mmr_variance must be 0 for automatic, or at least 50.")
    if cfg["best_of"] % 2 == 0:
        raise QueueError("best_of must be 1, 3, 5 or 7.")
    if cfg["map_mode"] != "none" and not cfg["maps"]:
        raise QueueError("Add at least one map, or turn map selection off.")
    return cfg


STILL_SECONDS = 600  # how long players have to say they still want to queue


def result_choices(cfg: dict) -> list[str]:
    """What players can vote for: the team that won."""
    return ["0", "1"] + (["tie"] if cfg["allow_tie"] else [])


def read_result(choice: str) -> int:
    return TIE if choice == "tie" else int(choice)


# Matches from an old bot whose queue is gone here, like a season from before a reset. They're kept, but not listed or counted.
SHOWN = ("NOT (json_extract(m.data,'$.imported') IS NOT NULL AND "
         "EXISTS(SELECT 1 FROM queues q WHERE q.id=m.queue_id AND q.archived))")


class Engine(Corrections, Games, Ladders, AutoRoles, Insights):
    def __init__(self, path=":memory:", clock=time.time, rng=None):
        self.clock = clock
        self.rng = rng or random.Random()
        self.listeners = []
        self._depth = 0
        self._events = []
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        for unused in ("api_tokens", "webhooks", "decays"):  # features nobody ever used, taken out in December 2026
            self.db.execute(f"DROP TABLE IF EXISTS {unused}")
        self._add_ladders()
        if "pictured" not in [c["name"] for c in self._all("PRAGMA table_info(users)")]:
            self._run("ALTER TABLE users ADD COLUMN pictured REAL NOT NULL DEFAULT 0")
        # Fill in settings added since this database was written. Old matches were single games.
        for table, extra in (("queues", {}), ("matches", {"best_of": 1})):
            for row in self._all(f"SELECT id, config FROM {table}"):
                cfg = json.loads(row["config"])
                if "dodge_limit" not in cfg and cfg.get("dodge_ban_seconds") == 180:
                    del cfg["dodge_ban_seconds"]  # the old default, from when every dodge was a ban
                if DEFAULTS.keys() - cfg.keys():
                    self._run(f"UPDATE {table} SET config=? WHERE id=?",
                              json.dumps({**DEFAULTS, **extra, **cfg}), row["id"])
        # Servers still on the old default ranks get the new ones. Any staff changed or gave a role to are left alone.
        now = self.ranks()
        if [(r["min_mmr"], r["min_duel"]) for r in now] == OLD_RANKS and now[0]["name"] == "Bronze I" \
                and now[-1]["name"] == "Supersonic Legend" and not any(r["role_id"] for r in now):
            self._run("DELETE FROM ranks")
        if not self._one("SELECT 1 FROM ranks"):
            self.db.executemany("INSERT INTO ranks(name,min_mmr,min_duel,color) VALUES(?,?,?,?)", DEFAULT_RANKS)
        self.cap_past_matches()

    # ---------- plumbing ----------
    def _all(self, sql, *args):
        return self.db.execute(sql, args).fetchall()

    def _one(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def _run(self, sql, *args):
        return self.db.execute(sql, args)

    @contextmanager
    def tx(self):
        if self._depth:
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
            return
        self.db.execute("BEGIN IMMEDIATE")
        self._depth = 1
        try:
            yield
        except BaseException:
            self.db.execute("ROLLBACK")
            self._events.clear()
            raise
        else:
            self.db.execute("COMMIT")
        finally:
            self._depth = 0
        events, self._events = list(dict.fromkeys(self._events)), []
        for event in events:
            for listener in list(self.listeners):
                try:
                    listener(*event)
                except Exception:
                    log.exception("listener failed for %s", event)

    def _emit(self, kind, ident):
        self._events.append((kind, ident))

    def audit(self, actor, action):
        with self.tx():
            self._run("INSERT INTO audit(at,actor,action) VALUES(?,?,?)", self.clock(), str(actor), action)

    def get_meta(self, key, default=None):
        row = self._one("SELECT value FROM meta WHERE key=?", key)
        return json.loads(row["value"]) if row else default

    def set_meta(self, key, value):
        self._run("INSERT OR REPLACE INTO meta VALUES(?,?)", key, json.dumps(value))

    # ---------- users ----------
    def upsert_user(self, uid, name, avatar=""):
        with self.tx():
            self._run("INSERT INTO users(id,name,avatar) VALUES(?,?,?) ON CONFLICT(id) "
                      "DO UPDATE SET name=excluded.name, avatar=excluded.avatar", str(uid), name, avatar)

    def old_pictures(self, limit):
        """Players whose profile picture hasn't been looked up in the past day."""
        return [r["id"] for r in self._all("SELECT id FROM users WHERE pictured<? ORDER BY pictured, id LIMIT ?",
                                           self.clock() - 86400, limit)]

    def set_picture(self, uid, avatar):
        """avatar is None if it couldn't be found, which keeps the one we have."""
        self._run("UPDATE users SET pictured=?, avatar=coalesce(?,avatar) WHERE id=?", self.clock(), avatar, str(uid))

    def user(self, uid):
        row = self._one("SELECT * FROM users WHERE id=?", str(uid))
        if not row:
            raise QueueError("That player isn't known yet. They need to sign in or use the bot once.")
        return row

    def user_view(self, uid):
        row = self._one("SELECT id,name,avatar FROM users WHERE id=?", str(uid))
        return dict(row) if row else {"id": str(uid), "name": "Unknown", "avatar": ""}

    def ban(self, uid, seconds, reason, actor):
        with self.tx():
            user = self.user(uid)
            if not 60 <= seconds <= 315360000:
                raise QueueError("A ban must last at least a minute.")
            self._ban(uid, seconds, reason or "Banned by staff")
            self._leave_all(uid)
            self.audit(actor, f"banned {user['name']} for {seconds // 60} min: {reason}")

    def _ban(self, uid, seconds, reason):
        self._run("UPDATE users SET banned_until=max(banned_until,?), ban_reason=? WHERE id=?",
                  self.clock() + seconds, reason[:200], str(uid))
        self._emit("user", str(uid))

    def unban(self, uid, actor):
        with self.tx():
            user = self.user(uid)
            self._run("UPDATE users SET banned_until=0, ban_reason='' WHERE id=?", str(uid))
            self.audit(actor, f"unbanned {user['name']}")
            self._emit("user", str(uid))

    def unban_quietly(self, uid):
        self._run("UPDATE users SET banned_until=0, ban_reason='' WHERE id=?", str(uid))

    def remove_players(self, uids, actor):
        """Undo everything these players took part in. Used to clean up after testing."""
        uids = [str(u) for u in uids]
        marks = ",".join("?" * len(uids))
        with self.tx():
            count = 0
            for m in self._all(f"SELECT * FROM matches WHERE phase<>'cancelled' AND id IN (SELECT match_id FROM "
                               f"match_players WHERE user_id IN ({marks})) ORDER BY id DESC", *uids):
                if m["phase"] == "done":
                    self._correct(m, None)
                else:
                    self._cancel(m["id"], "Test match cleared")
                count += 1
            for uid in uids:
                self._leave_all(uid)
            for table in ("ratings", "dodges", "edits", "game_stats"):
                self._run(f"DELETE FROM {table} WHERE user_id IN ({marks})", *uids)
            self._run(f"DELETE FROM users WHERE id IN ({marks})", *uids)
            self.audit(actor, f"cleared {count} test matches")
        return count

    def bans(self):
        return [dict(r) for r in self._all(
            "SELECT id,name,avatar,banned_until,ban_reason FROM users WHERE banned_until>?", self.clock())]

    # ---------- queues ----------
    def queue(self, qid):
        row = self._one("SELECT * FROM queues WHERE id=? AND archived=0", qid)
        if not row:
            raise QueueError("That queue doesn't exist.")
        return row

    def queues(self):
        return self._all("SELECT * FROM queues WHERE archived=0 ORDER BY id")

    def _clean_name(self, name):
        name = str(name).strip()[:50]
        if not name:
            raise QueueError("Give the queue a name.")
        return name

    def create_queue(self, name, config, actor, channel_id=""):
        with self.tx():
            name, cfg = self._clean_name(name), clean_config(config)
            if "start_mmr" not in config and cfg["team_size"] > 1:
                cfg["start_mmr"] = 1000  # with 600 for 1v1, new players start in the middle rank either way
            qid = self._run("INSERT INTO queues(name,config,channel_id,changed_at) VALUES(?,?,?,?)",
                            name, json.dumps(cfg), str(channel_id or ""), self.clock()).lastrowid
            self._own_ladder(qid)
            self.audit(actor, f"created queue {name}")
            self._emit("queue", qid)
        return qid

    def update_queue(self, qid, actor, name=None, config=None, channel_id=None):
        """Matches keep the settings they started with; changes apply to the next one."""
        with self.tx():
            q = self.queue(qid)
            cfg = clean_config(config or {}, json.loads(q["config"]))
            name = q["name"] if name is None else self._clean_name(name)
            self._run("UPDATE queues SET name=?, config=? WHERE id=?", name, json.dumps(cfg), qid)
            if channel_id is not None and str(channel_id) != q["channel_id"]:
                if q["message_id"]:
                    self._emit("panel", f"{q['channel_id']}/{q['message_id']}")
                self._run("UPDATE queues SET channel_id=?, message_id='' WHERE id=?", str(channel_id), qid)
            self.audit(actor, f"updated queue {name}")
            self._emit("queue", qid)
            self._try_pop(qid)

    def set_queue_message(self, qid, message_id):
        self._run("UPDATE queues SET message_id=? WHERE id=?", str(message_id), qid)

    def archive_queue(self, qid, actor):
        with self.tx():
            q = self.queue(qid)
            if self._one("SELECT 1 FROM matches WHERE queue_id=? AND phase NOT IN ('done','cancelled')", qid):
                raise QueueError("Finish or cancel this queue's active matches first.")
            self._run("DELETE FROM entries WHERE queue_id=?", qid)
            self._run("UPDATE queues SET archived=1 WHERE id=?", qid)
            self.audit(actor, f"deleted queue {q['name']}")
            self._emit("queue", qid)

    def new_season(self, qid, actor):
        with self.tx():
            q = self.queue(qid)
            if self._one("SELECT 1 FROM matches WHERE ladder=? AND phase NOT IN ('done','cancelled')", q["ladder"]):
                raise QueueError("Finish or cancel this queue's active matches first.")
            self._run("UPDATE ladders SET season=? WHERE id=?", q["season"] + 1, q["ladder"])
            self._run("UPDATE queues SET season=? WHERE ladder=?", q["season"] + 1, q["ladder"])
            self.audit(actor, f"started season {q['season'] + 1} of {q['name']}")
            self._emit("queue", qid)
            self._emit("season", f"{qid}:{q['season']}")

    def entries(self, qid):
        return self._all("SELECT * FROM entries WHERE queue_id=? ORDER BY priority DESC, joined_at, id", qid)

    def active_match_of(self, uid):
        return self._one("SELECT m.* FROM matches m JOIN match_players p ON p.match_id=m.id "
                         "WHERE p.user_id=? AND m.phase NOT IN ('done','cancelled')", str(uid))

    def _check_can_play(self, uid):
        user = self.user(uid)
        if user["banned_until"] > self.clock():
            mins = int((user["banned_until"] - self.clock()) // 60) + 1
            raise QueueError(f"{user['name']} can't queue for another {mins} min ({user['ban_reason']}).")
        match = self.active_match_of(uid)
        if match:
            raise QueueError(f"{user['name']} is already in match #{match['id']}.")

    def join(self, qid, uid):
        """Join, bringing your party along. Returns everyone who was added."""
        uid = str(uid)
        with self.tx():
            if self._reclaim(qid, uid):
                return [uid]
            q, waiting = self.queue(qid), [x["user_id"] for x in self.entries(qid)]
            cfg = json.loads(q["config"])
            if cfg["locked"]:
                raise QueueError(f"{q['name']} is locked right now.")
            if uid in waiting:
                raise QueueError("You're already in this queue.")
            party = self.party(uid) if cfg["team_size"] > 1 else [uid]
            if len(party) > cfg["team_size"]:
                raise QueueError(f"Your party of {len(party)} is too big for teams of {cfg['team_size']}.")
            coming = [uid, *(u for u in party if u != uid and u not in waiting)]
            for u in coming:
                self._check_can_play(u)
            spots = cfg["team_size"] * 2 - len(waiting)
            if 0 < spots < len(coming):
                raise QueueError(f"Your party needs {len(coming)} spots and only {spots} "
                                 f"{'is' if spots == 1 else 'are'} left.")
            for u in coming:
                self._add_entry(qid, u)
            self._run("UPDATE parties SET at=? WHERE party=(SELECT party FROM parties WHERE user_id=?)",
                      self.clock(), uid)
            self._try_pop(qid)
        return coming

    def add_player(self, qid, uid, actor):
        """Staff adding someone. Works on a locked queue and leaves their party out of it."""
        uid = str(uid)
        with self.tx():
            q = self.queue(qid)
            self._check_can_play(uid)
            if self._one("SELECT 1 FROM entries WHERE queue_id=? AND user_id=?", qid, uid):
                raise QueueError("They're already in this queue.")
            self._add_entry(qid, uid)
            self.audit(actor, f"added {self.user(uid)['name']} to {q['name']}")
            self._try_pop(qid)

    def kick(self, qid, uid, actor):
        with self.tx():
            q = self.queue(qid)
            if not self._one("SELECT 1 FROM entries WHERE queue_id=? AND user_id=?", qid, str(uid)):
                raise QueueError("They're not in this queue.")
            self.leave(qid, uid)
            self.audit(actor, f"removed {self.user(uid)['name']} from {q['name']}")

    def set_locked(self, qid, locked, actor):
        with self.tx():
            q = self.queue(qid)
            cfg = json.loads(q["config"])
            if cfg["locked"] == locked:
                raise QueueError(f"{q['name']} is already {'locked' if locked else 'open'}.")
            self._run("UPDATE queues SET config=? WHERE id=?", json.dumps({**cfg, "locked": locked}), qid)
            self.audit(actor, f"{'locked' if locked else 'unlocked'} {q['name']}")
            self._emit("queue", qid)

    def start_with(self, qid, uids, actor):
        """Staff: start a match with exactly these players, skipping the queue."""
        uids = list(dict.fromkeys(str(u) for u in uids))
        with self.tx():
            q = self.queue(qid)
            size = json.loads(q["config"])["team_size"] * 2
            if len(uids) != size:
                raise QueueError(f"{q['name']} needs exactly {size} players, and there "
                                 f"{'is' if len(uids) == 1 else 'are'} {len(uids)}.")
            for uid in uids:
                self._check_can_play(uid)
            mid = self._new_match(q, uids)
            self.audit(actor, f"started match #{mid} in {q['name']} from voice")
        return mid

    # ---------- parties ----------
    def party(self, uid):
        """Everyone in this player's party, or just them."""
        rows = self._all("SELECT b.user_id FROM parties a JOIN parties b ON b.party=a.party "
                         "WHERE a.user_id=? AND a.at>? ORDER BY b.rowid", str(uid), self.clock() - PARTY_LIFE)
        return [r["user_id"] for r in rows] if len(rows) > 1 else [str(uid)]

    def invite(self, sender, target):
        sender, target = str(sender), str(target)
        with self.tx():
            if sender == target:
                raise QueueError("Invite someone else.")
            party = self.party(sender)
            if target in party:
                raise QueueError("They're already in your party.")
            if len(party) >= PARTY_MAX:
                raise QueueError(f"A party can have up to {PARTY_MAX} players.")
            self._run("INSERT OR REPLACE INTO invites VALUES(?,?,?)", sender, target, self.clock())

    def accept(self, sender, target):
        """Join the party of whoever invited you, leaving any party you were in."""
        sender, target = str(sender), str(target)
        with self.tx():
            if not self._run("DELETE FROM invites WHERE sender=? AND target=? AND at>?",
                             sender, target, self.clock() - INVITE_WINDOW).rowcount:
                raise QueueError("That invite isn't for you, or it has run out.")
            party = self.party(sender)
            if len(party) >= PARTY_MAX:
                raise QueueError("That party is full.")
            self._quit_party(target)
            if len(party) == 1:
                self._quit_party(sender)  # clears a party that has run out
                new = self._one("SELECT coalesce(max(party),0)+1 n FROM parties")["n"]
                self._run("INSERT INTO parties VALUES(?,?,?)", sender, new, self.clock())
            pid = self._one("SELECT party FROM parties WHERE user_id=?", sender)["party"]
            self._run("INSERT INTO parties VALUES(?,?,?)", target, pid, self.clock())
            self._run("UPDATE parties SET at=? WHERE party=?", self.clock(), pid)
            for u in self.party(sender):
                self._emit("party", u)
        return self.party(sender)

    def leave_party(self, uid):
        with self.tx():
            party = self.party(uid)
            if len(party) == 1:
                raise QueueError("You're not in a party.")
            self._quit_party(str(uid))
            for u in party:
                self._emit("party", u)

    def _quit_party(self, uid):
        row = self._one("SELECT party FROM parties WHERE user_id=?", uid)
        if row:
            self._run("DELETE FROM parties WHERE user_id=?", uid)
            self._run("DELETE FROM parties WHERE party=? AND (SELECT count(*) FROM parties WHERE party=?)=1",
                      row["party"], row["party"])

    def _parties_in(self, ids):
        found = {tuple(sorted(u for u in self.party(uid) if u in ids)) for uid in ids}
        return sorted(p for p in found if len(p) > 1)

    def ign(self, uid):
        row = self._one("SELECT name FROM igns WHERE user_id=?", str(uid))
        return row["name"] if row else ""

    def set_ign(self, uid, name):
        name = " ".join(str(name).split())[:32]
        if name:
            self._run("INSERT OR REPLACE INTO igns VALUES(?,?)", str(uid), name)
        else:
            self._run("DELETE FROM igns WHERE user_id=?", str(uid))
        return name

    def _add_entry(self, qid, uid, priority=0):
        self._run("INSERT OR IGNORE INTO entries(queue_id,user_id,joined_at,priority) VALUES(?,?,?,?)",
                  qid, uid, self.clock(), priority)
        check = self.get_meta("still", {}).get(str(qid))
        if check and uid in check["ask"]:  # joining again is an answer too
            self._save_check(qid, {**check, "ask": [u for u in check["ask"] if u != uid]})
        self._touch(qid)

    def _touch(self, qid):
        self._run("UPDATE queues SET changed_at=? WHERE id=?", self.clock(), qid)
        self._emit("queue", qid)

    def leave(self, qid, uid):
        with self.tx():
            self.queue(qid)
            if not self._run("DELETE FROM entries WHERE queue_id=? AND user_id=?", qid, str(uid)).rowcount:
                raise QueueError("You're not in this queue.")
            self._touch(qid)

    def _leave_all(self, uid):
        for row in self._all("SELECT queue_id FROM entries WHERE user_id=?", str(uid)):
            self._run("DELETE FROM entries WHERE queue_id=? AND user_id=?", row["queue_id"], str(uid))
            self._touch(row["queue_id"])

    def clear_queue(self, qid, actor):
        with self.tx():
            q = self.queue(qid)
            self._run("DELETE FROM entries WHERE queue_id=?", qid)
            self._touch(qid)
            self.audit(actor, f"emptied queue {q['name']}")

    # ---------- matches ----------
    def match(self, mid):
        row = self._one("SELECT * FROM matches WHERE id=?", mid)
        if not row:
            raise QueueError("That match doesn't exist.")
        return row

    def players(self, mid):
        return self._all("SELECT * FROM match_players WHERE match_id=? ORDER BY slot", mid)

    def _ids(self, mid):
        return [p["user_id"] for p in self.players(mid)]

    def _set(self, mid, **cols):
        if "data" in cols:
            cols["data"] = json.dumps(cols["data"])
        self._run(f"UPDATE matches SET {', '.join(f'{c}=?' for c in cols)} WHERE id=?", *cols.values(), mid)
        self._emit("match", mid)

    def _try_pop(self, qid):
        for m in self._all("SELECT id FROM matches WHERE queue_id=? AND phase='ready' ORDER BY id", qid):
            self._fill(m["id"])
        q = self.queue(qid)
        cfg = json.loads(q["config"])
        size = cfg["team_size"] * 2
        while len(waiting := self.entries(qid)) >= size:
            self._new_match(q, [e["user_id"] for e in waiting[:size]], self.clock() - min(e["joined_at"] for e in waiting[:size]))

    def _new_match(self, q, picked, waited=0):
        ready = json.loads(q["config"])["ready_seconds"]
        mid = self._run("INSERT INTO matches(queue_id,ladder,season,phase,config,created_at,deadline,data) "
                        "VALUES(?,?,?,'ready',?,?,?,?)", q["id"], q["ladder"], q["season"], q["config"], self.clock(),
                        self.clock() + ready, json.dumps({"waited": round(waited)} if waited >= 1 else {})).lastrowid
        for slot, uid in enumerate(picked):
            self._run("INSERT INTO match_players(match_id,user_id,slot) VALUES(?,?,?)", mid, uid, slot)
            self._leave_all(uid)
        self._emit("match", mid)
        if ready == 0:
            self._start_teams(mid)
        return mid

    def _in_match(self, m, uid):
        if str(uid) not in self._ids(m["id"]):
            raise QueueError("You're not in this match.")

    def ready(self, mid, uid):
        with self.tx():
            m = self.match(mid)
            self._in_match(m, uid)
            if m["phase"] != "ready":
                raise QueueError("Ready-up is over for this match.")
            self._run("UPDATE match_players SET ready=1 WHERE match_id=? AND user_id=?", mid, str(uid))
            self._emit("match", mid)
            if all(p["ready"] for p in self.players(mid)) and not json.loads(m["data"]).get("open"):
                self._start_teams(mid)

    def decline(self, mid, uid):
        with self.tx():
            m = self.match(mid)
            self._in_match(m, uid)
            if m["phase"] != "ready":
                raise QueueError("Ready-up is over for this match.")
            self._fail_ready(m, [str(uid)])

    def _fail_ready(self, m, missing, expired=False):
        """Warn or ban whoever dodged and fill their spots from the queue. If nobody's waiting, hold the match for a while."""
        mid, qid, cfg, data = m["id"], m["queue_id"], json.loads(m["config"]), json.loads(m["data"])
        rematch, held = "rematch_of" in data, bool(data.get("open"))  # a rematch's players never queued for it
        gave_up, bans = expired and held, {}
        if cfg["dodge_ban_seconds"] and not rematch and not gave_up:  # a late sub may have had only seconds to press Ready
            for uid in missing:
                bans[uid] = self._dodged(uid, mid, cfg)
        slots = {p["user_id"]: p["slot"] for p in self.players(mid)}
        locked = json.loads(self.queue(qid)["config"])["locked"]
        if gave_up or (rematch or locked) and len(self.entries(qid)) < len(missing):
            back = [] if rematch else [u for u in slots if u not in missing]
            self._cancel(mid, "No sub was found in time" if gave_up else "Not everyone readied up")
            for uid in back:
                self._add_entry(qid, uid, priority=1)
            self._try_pop(qid)
            return
        for uid in missing:
            data.setdefault("open", []).append({"out": uid, "slot": slots[uid], "ban": bans.get(uid)})
            self._run("DELETE FROM match_players WHERE match_id=? AND user_id=?", mid, uid)
        self._set(mid, data=data)
        self._fill(mid)
        data = json.loads(self.match(mid)["data"])
        fresh = [spot for spot in data["open"] if spot["out"] in missing]
        if fresh:
            for spot in fresh:
                spot["held"] = True
                data.setdefault("swaps", []).append({"out": spot["out"], "new": None, "dodged": True})
            self._set(mid, data=data, deadline=self.clock() + SUB_WAIT)

    def _fill(self, mid):
        """Give a match's open spots to whoever has waited longest in its queue."""
        m = self.match(mid)
        data = json.loads(m["data"])
        spots, waiting = data.get("open", []), [e["user_id"] for e in self.entries(m["queue_id"])]
        if m["phase"] != "ready" or not spots or not waiting:
            return
        for spot, sub in zip(list(spots), waiting):
            spots.remove(spot)
            self._leave_all(sub)
            self._run("INSERT INTO match_players(match_id,user_id,slot) VALUES(?,?,?)", mid, sub, spot["slot"])
            data.setdefault("swaps", []).append({"out": spot["out"], "new": sub, "dodged": not spot.get("held")})
        self._set(mid, data=data, **({} if spots else {"deadline": self.clock() + json.loads(m["config"])["ready_seconds"]}))

    @staticmethod
    def spot_kept(m, uid):
        """The spot this player gave up by dodging, if they can still take it back. That works once per match."""
        data = json.loads(m["data"])
        if m["phase"] != "ready" or any(s.get("back") and s["out"] == str(uid) for s in data.get("swaps", [])):
            return None
        return next((s for s in data.get("open", []) if s["out"] == str(uid)), None)

    def _reclaim(self, qid, uid):
        """Let someone who dodged by accident back into their match while it looks for a sub, as if they never left."""
        for m in self._all("SELECT * FROM matches WHERE queue_id=? AND phase='ready' ORDER BY id DESC", qid):
            spot = self.spot_kept(m, uid)
            if spot:
                break
        else:
            return False
        mid, data, ban = m["id"], json.loads(m["data"]), spot.get("ban")
        self._run("DELETE FROM dodges WHERE user_id=? AND match_id=?", uid, mid)
        if ban and self.user(uid)["banned_until"] == ban["until"]:  # not if staff have banned them since
            self._run("UPDATE users SET banned_until=0, ban_reason='' WHERE id=?", uid)
            for match, at in ban["dodges"]:
                self._run("INSERT INTO dodges(user_id,match_id,at) VALUES(?,?,?)", uid, match, at)
            self._emit("user", uid)
        self._check_can_play(uid)
        data["open"].remove(spot)
        self._leave_all(uid)
        self._run("INSERT INTO match_players(match_id,user_id,slot) VALUES(?,?,?)", mid, uid, spot["slot"])
        data.setdefault("swaps", []).append({"out": uid, "new": uid, "dodged": False, "back": True})
        self._set(mid, data=data, **({} if data["open"] else
                                     {"deadline": self.clock() + json.loads(m["config"])["ready_seconds"]}))
        return True

    def _dodged(self, uid, mid, cfg):
        """Count a dodge. Reaching the limit within a week is a ban, and the count starts over.

        Returns what it takes to undo that ban, or None if there wasn't one.
        """
        now, limit, undo = self.clock(), cfg["dodge_limit"], None
        before = [[r["match_id"], r["at"]] for r in self._all("SELECT match_id, at FROM dodges WHERE user_id=?", uid)]
        self._run("INSERT INTO dodges(user_id,match_id,at) VALUES(?,?,?)", uid, mid, now)
        count = self.dodges(uid)
        if count >= limit:
            self._ban(uid, cfg["dodge_ban_seconds"], f"Dodged {count} {'match' if count == 1 else 'matches'} in a week")
            self._run("DELETE FROM dodges WHERE user_id=?", uid)
            undo = {"until": self.user(uid)["banned_until"], "dodges": before}
        # Listeners tell the player: match, player, dodges so far, limit, ban length.
        self._emit("dodge", f"{mid}:{uid}:{count}:{limit}:{cfg['dodge_ban_seconds']}")
        return undo

    def dodges(self, uid):
        return self._one("SELECT count(*) n FROM dodges WHERE user_id=? AND at>?",
                         str(uid), self.clock() - DODGE_WINDOW)["n"]

    def _start_teams(self, mid):
        m = self.match(mid)
        cfg = json.loads(m["config"])
        if "rematch_of" in json.loads(m["data"]):
            self._start_map(mid)  # same teams and MMR choice as last time
        elif self._open_votes(cfg):
            self._set(mid, phase="teamvote", deadline=self.clock() + cfg["vote_seconds"])
        else:
            self._settle(mid)

    @staticmethod
    def _open_votes(cfg):
        """What players can vote on before teams are made. Turning MMR off is only ever an extra, never its own vote."""
        if cfg["team_mode"] != "vote" or cfg["team_size"] == 1:
            return []
        return ["team", "mmr"] if cfg["mmr_mode"] == "vote" else ["team"]

    def _settle(self, mid):
        """Fix whether the match counts for MMR, then make the teams."""
        m = self.match(mid)
        cfg, tally = json.loads(m["config"]), self.tally(mid, "mmr")
        ranked = cfg["mmr_mode"] != "off"
        if cfg["mmr_mode"] == "vote":  # on, unless most of the match wants it off
            ranked = tally.get("off", 0) < self.needed(mid)
        self._set(mid, data={**json.loads(m["data"]), "ranked": ranked})
        method = "random" if cfg["team_size"] == 1 else cfg["team_mode"]
        self._assign(mid, self._top(mid, "team", "captains") if method == "vote" else method)

    def _assign(self, mid, method):
        m = self.match(mid)
        cfg, ids = json.loads(m["config"]), self._ids(mid)
        ratings = {u: self.mmr(m["queue_id"], u) for u in ids}
        parties = self._parties_in(ids)
        if method == "captains":
            # Two players at random lead, from different parties. Which of them picks first is random too.
            self.rng.shuffle(ids)
            first, *rest = ids
            friends = next((p for p in parties if first in p), ())
            second = next(u for u in rest if u not in friends)
            side = self.rng.randrange(2)  # which colour the captain who picks first gets
            self._set(mid, phase="draft", deadline=self.clock() + cfg["vote_seconds"],
                      data={**json.loads(m["data"]), "method": method, "last_pick": 1 - side,
                            "captains": [second, first] if side else [first, second]})
            self._draft(mid, first, side)
            self._draft(mid, second, 1 - side)
            self._fill_last_team(mid)
            return
        if method == "random":
            teams = shuffle_teams(ids, self.rng, parties)
        else:
            teams = balance(ratings, self.rng, cfg["top_weight"] / 100, parties)
        for team, members in enumerate(teams):
            for uid in members:
                self._put_team(mid, uid, team)
        self._set(mid, data={**json.loads(m["data"]), "method": method})
        self._start_map(mid)

    def _put_team(self, mid, uid, team):
        self._run("UPDATE match_players SET team=? WHERE match_id=? AND user_id=?", team, mid, uid)

    def draft_turn(self, m):
        """User id of the captain whose pick it is."""
        return json.loads(m["data"])["captains"][self._draft_side(m)]

    def _draft_side(self, m):
        """The smaller team picks. When they're level, it's the captain who didn't pick last: A, B, A, B ..."""
        sizes = self._team_sizes(m["id"])
        return int(sizes[0] > sizes[1]) if sizes[0] != sizes[1] else 1 - json.loads(m["data"]).get("last_pick", 1)

    def _team_sizes(self, mid):
        teams = [p["team"] for p in self.players(mid)]
        return teams.count(0), teams.count(1)

    def _draft(self, mid, uid, side):
        """Put a player on a team, along with any of their party who still fit."""
        size = json.loads(self.match(mid)["config"])["team_size"]
        free = [p["user_id"] for p in self.players(mid) if p["team"] is None]
        captains = json.loads(self.match(mid)["data"])["captains"]
        for u in [uid, *(x for x in self.party(uid) if x != uid and x in free and x not in captains)]:
            if self._team_sizes(mid)[side] < size:
                self._put_team(mid, u, side)

    def _fill_last_team(self, mid):
        """Once a team is full the rest is decided, so finish the draft."""
        size, sizes = json.loads(self.match(mid)["config"])["team_size"], self._team_sizes(mid)
        if size in sizes:
            for p in self.players(mid):
                if p["team"] is None:
                    self._put_team(mid, p["user_id"], 1 - sizes.index(size))
            self._start_map(mid)

    def pick(self, mid, captain, uid):
        with self.tx():
            m = self.match(mid)
            if m["phase"] != "draft":
                raise QueueError("There's no draft running.")
            if self.draft_turn(m) != str(captain):
                raise QueueError("It's not your pick.")
            self._pick(m, str(uid))

    def _pick(self, m, uid):
        mid, cfg, data = m["id"], json.loads(m["config"]), json.loads(m["data"])
        free = [p["user_id"] for p in self.players(mid) if p["team"] is None]
        if uid not in free:
            raise QueueError("That player isn't available.")
        data["last_pick"] = self._draft_side(m)
        self._draft(mid, uid, data["last_pick"])
        self._set(mid, data=data, deadline=self.clock() + cfg["vote_seconds"])
        self._fill_last_team(mid)

    def _start_map(self, mid):
        m = self.match(mid)
        cfg, data = json.loads(m["config"]), json.loads(m["data"])
        maps = cfg["maps"]
        if cfg["map_mode"] == "vote" and len(maps) > 1:
            data["maps"] = self.rng.sample(maps, min(5, len(maps)))
            self._set(mid, phase="mapvote", data=data, deadline=self.clock() + cfg["vote_seconds"])
        else:
            self._go_live(mid, self.rng.choice(maps) if cfg["map_mode"] != "none" else "")

    def _go_live(self, mid, map_name):
        """Start play, first waiting for everyone to be in voice if the queue has a lobby. A 1v1 never waits."""
        m = self.match(mid)
        cfg, data = json.loads(m["config"]), json.loads(m["data"])
        if cfg["lobby_details"]:  # only ever shown in the match channel
            data["lobby"] = {"name": f"match{mid}", "password": f"{secrets.randbelow(10000):04}"}
        self._set(mid, map=map_name, data=data)
        if cfg["lobby_channel_id"] and cfg["temp_channels"] and cfg["team_size"] > 1:
            self._set(mid, phase="gather", deadline=self.clock() + cfg["gather_seconds"])
        else:
            self._play(mid)

    def _play(self, mid):
        cfg = json.loads(self.match(mid)["config"])
        data = json.loads(self.match(mid)["data"])
        data.setdefault("live_at", self.clock())  # for the timer on the website
        self._set(mid, phase="live", data=data, deadline=self.clock() + cfg["match_timeout_seconds"])

    def arrive(self, mid, present):
        """Record which players are in voice. Starts the match once all are."""
        with self.tx():
            m = self.match(mid)
            if m["phase"] != "gather":
                return
            data, ids = json.loads(m["data"]), self._ids(mid)
            here = [u for u in ids if u in {str(p) for p in present}]
            if len(here) == len(ids):
                self._play(mid)
            elif here != data.get("here", []):
                self._set(mid, data={**data, "here": here})

    def start_now(self, mid):
        """Stop waiting for the lobby, for example because that channel was deleted."""
        with self.tx():
            if self.match(mid)["phase"] == "gather":
                self._play(mid)

    def force(self, mid, actor):
        """Staff: skip whatever the match is waiting for."""
        with self.tx():
            m = self.match(mid)
            if m["phase"] == "live" or m["phase"] not in ACTIVE:
                raise QueueError("That match has already started. Use /result to score it."
                                 if m["phase"] == "live" else "That match is over.")
            if m["phase"] == "ready":
                if json.loads(m["data"]).get("open"):
                    raise QueueError("That match is still short a player. Add one with /queueadd first.")
                self._run("UPDATE match_players SET ready=1 WHERE match_id=?", mid)
                self._start_teams(mid)
            else:
                self._expire(m)
            self.audit(actor, f"moved match #{mid} along")

    # ---------- votes ----------
    def tally(self, mid, kind):
        return {r["choice"]: r["n"] for r in self._all(
            "SELECT choice, count(*) n FROM votes WHERE match_id=? AND kind=? GROUP BY choice", mid, kind)}

    def needed(self, mid):
        return len(self.players(mid)) // 2 + 1

    def _choices(self, m, kind):
        cfg = json.loads(m["config"])
        if m["phase"] == "teamvote" and kind in self._open_votes(cfg):
            return ["off"] if kind == "mmr" else ["captains", "random"]
        if kind == "map" and m["phase"] == "mapvote":
            return json.loads(m["data"])["maps"]
        if kind == "winner" and m["phase"] == "live":
            if cfg["report_mode"] == "staff":
                raise QueueError("Only staff can report results in this queue.")
            return result_choices(cfg)
        if kind == "start" and m["phase"] == "gather":
            return ["yes"]
        if kind == "cancel" and m["phase"] in ACTIVE[1:]:
            return ["yes"]
        raise QueueError("That vote isn't open right now.")

    def vote(self, mid, uid, kind, choice):
        uid, choice = str(uid), str(choice)
        with self.tx():
            m = self.match(mid)
            self._in_match(m, uid)
            if choice not in self._choices(m, kind):
                raise QueueError("That isn't one of the options.")
            old = self._one("SELECT choice FROM votes WHERE match_id=? AND kind=? AND user_id=?", mid, kind, uid)
            if old and old["choice"] == choice:  # pressing the same button again takes the vote back
                self._run("DELETE FROM votes WHERE match_id=? AND kind=? AND user_id=?", mid, kind, uid)
            else:
                self._run("INSERT OR REPLACE INTO votes VALUES(?,?,?,?)", mid, kind, uid, choice)
            self._emit("match", mid)
            tally, need = self.tally(mid, kind), self.needed(mid)
            leader = next((c for c, n in tally.items() if n >= need), None)
            everyone = sum(tally.values()) == len(self.players(mid))
            if kind in ("mmr", "team"):
                # Nobody has to vote on MMR, but once someone asks to turn it off the others get until the timer to agree.
                asked = self.tally(mid, "mmr").get("off", 0)
                if self._decided(mid, "team") and not 0 < asked < need:
                    self._close_vote(m)
            elif kind == "map":
                if leader or everyone:
                    self._close_vote(m)
            elif leader and kind == "cancel":
                self._cancel(mid, "Players voted to cancel")
            elif leader and kind == "start":
                self._play(mid)
            elif leader:
                self._finish(mid, read_result(leader))
            elif kind == "winner":
                data = json.loads(m["data"])
                if everyone:
                    self._close_results(mid)
                elif not data.get("voting") and not data.get("staff_needed"):
                    self._set(mid, data={**data, "voting": True}, deadline=self.clock() + RESULT_WINDOW)

    def _close_results(self, mid):
        """The most votes wins. With no votes, or a tie, staff have to settle it."""
        ranked = sorted(self.tally(mid, "winner").items(), key=lambda kv: -kv[1])
        if ranked and (len(ranked) == 1 or ranked[0][1] > ranked[1][1]):
            self._finish(mid, read_result(ranked[0][0]))
            return
        data = json.loads(self.match(mid)["data"])
        data.pop("voting", None)
        self._set(mid, data={**data, "staff_needed": "tie" if ranked else "none"}, deadline=None)

    def _decided(self, mid, kind):
        counts = self.tally(mid, kind).values()
        return max(counts, default=0) >= self.needed(mid) or sum(counts) == len(self.players(mid))

    # ---------- after a match ----------
    def _finished(self, mid, uid, window, what):
        m = self.match(mid)
        if json.loads(m["data"]).get("imported"):
            raise QueueError(f"That match came from the old bot, so you can't {what} for it.")
        self._in_match(m, uid)
        if m["phase"] != "done" or m["finished_at"] + window < self.clock():
            raise QueueError(f"It's too late to {what} for this match.")
        return m

    def vote_mvp(self, mid, uid, target):
        uid, target = str(uid), str(target)
        with self.tx():
            self._finished(mid, uid, MVP_WINDOW, "vote MVP")
            if target == uid:
                raise QueueError("You can't vote for yourself.")
            if target not in self._ids(mid):
                raise QueueError("That player wasn't in this match.")
            self._run("INSERT OR REPLACE INTO votes VALUES(?,'mvp',?,?)", mid, uid, target)
            self._emit("match", mid)

    def mvp(self, mid):
        """The player with the most MVP votes, or None while it's tied or nobody has voted."""
        top = sorted(self.tally(mid, "mvp").items(), key=lambda kv: -kv[1])
        return top[0][0] if top and (len(top) == 1 or top[0][1] > top[1][1]) else None

    def vote_rematch(self, mid, uid):
        """Ask for the same teams again. Starts at a majority; ready-up then confirms everyone."""
        uid = str(uid)
        with self.tx():
            m = self._finished(mid, uid, REMATCH_WINDOW, "ask for a rematch")
            data = json.loads(m["data"])
            if "rematch" in data:
                raise QueueError(f"The rematch is already on: match #{data['rematch']}.")
            if not self._run("DELETE FROM votes WHERE match_id=? AND kind='rematch' AND user_id=?", mid, uid).rowcount:
                self._run("INSERT INTO votes VALUES(?,'rematch',?,'yes')", mid, uid)
            self._emit("match", mid)
            if self.tally(mid, "rematch").get("yes", 0) >= self.needed(mid):
                self._rematch(m, data)

    def _rematch(self, m, data):
        q, players = self.queue(m["queue_id"]), self.players(m["id"])
        for p in players:
            self._check_can_play(p["user_id"])
        old, new = json.loads(m["config"]), json.loads(q["config"])
        cfg = new if new["team_size"] == old["team_size"] else old
        mid = self._run("INSERT INTO matches(queue_id,ladder,season,phase,config,data,created_at,deadline) "
                        "VALUES(?,?,?,'ready',?,?,?,?)", q["id"], q["ladder"], q["season"], json.dumps(cfg),
                        json.dumps({"method": data.get("method"), "ranked": data.get("ranked", True),
                                    "rematch_of": m["id"]}), self.clock(),
                        self.clock() + cfg["ready_seconds"]).lastrowid
        for p in players:
            self._run("INSERT INTO match_players(match_id,user_id,slot,team) VALUES(?,?,?,?)",
                      mid, p["user_id"], p["slot"], p["team"])
            self._leave_all(p["user_id"])
        self._set(m["id"], data={**data, "rematch": mid})
        self._emit("match", mid)
        if cfg["ready_seconds"] == 0:
            self._start_teams(mid)

    def _top(self, mid, kind, fallback):
        tally = self.tally(mid, kind)
        if not tally:
            return fallback
        best = max(tally.values())
        return self.rng.choice([c for c, n in tally.items() if n == best])

    def _close_vote(self, m):
        if m["phase"] == "teamvote":
            self._settle(m["id"])
        else:
            maps = json.loads(m["data"])["maps"]
            self._go_live(m["id"], self._top(m["id"], "map", self.rng.choice(maps)))

    # ---------- results ----------
    def _cancel(self, mid, reason):
        data = json.loads(self.match(mid)["data"])
        data["reason"] = reason
        for spot in data.pop("open", []):  # so the history shows who it was meant to be
            self._run("INSERT OR IGNORE INTO match_players(match_id,user_id,slot) VALUES(?,?,?)", mid, spot["out"], spot["slot"])
        self._set(mid, phase="cancelled", data=data, winner=None, deadline=None, finished_at=self.clock())

    def _rate(self, m, winner, before):
        """before maps user id to (mmr, sigma); returns the same after the match."""
        cfg = json.loads(m["config"])
        rows = self.players(m["id"])
        teams = [[p["user_id"] for p in rows if p["team"] == t] for t in (0, 1)]
        scores = (0.5, 0.5) if winner == TIE else (1.0 - winner, float(winner))
        rated = update([[before[u] for u in t] for t in teams], scores,
                       cfg["mmr_change"], cfg["top_weight"] / 100, cfg["mmr_variance"], cfg["mmr_static"])
        return {u: (max(min(cfg["mmr_floor"], before[u][0]), mmr), sigma)
                for team, new in zip(teams, rated) for u, (mmr, sigma) in zip(team, new)}

    def _save_change(self, mid, uid, before, after):
        self._run("UPDATE match_players SET before=?, sigma_before=?, after=?, sigma_after=? "
                  "WHERE match_id=? AND user_id=?", *before, *after, mid, uid)

    def _finish(self, mid, winner):
        m = self.match(mid)
        qid, season, lid = m["queue_id"], m["season"], m["ladder"]
        before = {u: self.rating(qid, u, season, lid) for u in self._ids(mid)}
        after = self._rate(m, winner, before)
        data = json.loads(m["data"])
        for key in ("reason", "voting", "staff_needed", "reading", "reverted"):
            data.pop(key, None)
        self._set(mid, phase="done", winner=winner, finished_at=self.clock(), deadline=None, data=data)
        if data.get("ranked", True):  # otherwise nothing is saved with it, which keeps it out of records
            streaks = self._streaks(lid, season, before)
            for uid in before:
                self._save_change(mid, uid, before[uid], after[uid])
                self._put_rating(lid, season, uid, *after[uid])
                self._recount(lid, season, uid)
            if winner != TIE and json.loads(self._one("SELECT config FROM queues WHERE id=?", qid)["config"])["streaks"]:
                now, won = self._streaks(lid, season, before), {p["user_id"] for p in self.players(mid) if p["team"] == winner}
                hot = {"on": {u: now[u] for u in before if u in won and now[u] >= HOT},
                       "ended": {u: streaks[u] for u in before if u not in won and streaks[u] >= HOT}}
                if hot["on"] or hot["ended"]:
                    self._set(mid, data={**data, "streaks": hot})

    def _streaks(self, lid, season, uids):
        """How many each player has won in a row. Below 0 is losses."""
        found = {r["user_id"]: r["streak"] for r in self._all(
            "SELECT user_id, streak FROM ratings WHERE queue_id=? AND season=?", lid, season)}
        return {u: found.get(u, 0) for u in uids}

    def set_result(self, mid, winner, actor):
        """Staff: score, re-score or void a match. winner is 0, 1, TIE, or None to void."""
        if winner not in (0, 1, TIE, None):
            raise QueueError("Pick Blue Team, Orange Team, tie or cancel.")
        with self.tx():
            m = self.match(mid)
            if json.loads(m["data"]).get("imported") and m["phase"] == "cancelled":
                raise QueueError("That match came from the old bot and was cancelled, so it can't be scored again. "
                                 "Use /editstats to fix a player.")
            label = {0: "Blue Team win", 1: "Orange Team win", TIE: "tie", None: "cancelled"}[winner]
            if winner is not None and any(p["team"] is None for p in self.players(mid)):
                raise QueueError("Teams were never decided, so this match can't be scored.")
            data = json.loads(m["data"])
            if winner != m["winner"] and data.pop("score", None):  # it no longer fits the result
                self._set(mid, data=data)
            if m["phase"] == "done":
                self._correct(m, winner)
            elif winner is not None:
                self._finish(mid, winner)
            elif m["phase"] != "cancelled":
                self._cancel(mid, "Cancelled by staff")
            self.audit(actor, f"set match #{mid} to {label}")

    def settle(self, mid, winner, actor):
        """Staff deciding a match from the message that pinged them."""
        if self.match(mid)["phase"] != "live":
            raise QueueError("That match is already settled. Use /result to change it.")
        self.set_result(mid, winner, actor)

    def substitute(self, mid, out, new, actor):
        out, new = str(out), str(new)
        with self.tx():
            m = self.match(mid)
            if m["phase"] not in ACTIVE:
                raise QueueError("That match is over.")
            if out not in self._ids(mid):
                raise QueueError("The player to replace isn't in that match.")
            self._check_can_play(new)
            self._leave_all(new)
            self._run("UPDATE match_players SET user_id=?, ready=0 WHERE match_id=? AND user_id=?", new, mid, out)
            self._run("DELETE FROM votes WHERE match_id=? AND user_id=?", mid, out)
            data = json.loads(m["data"])
            if "captains" in data:
                data["captains"] = [new if c == out else c for c in data["captains"]]
            data.setdefault("swaps", []).append({"out": out, "new": new, "dodged": False})
            self._set(mid, data=data)
            self.audit(actor, f"match #{mid}: {self.user(new)['name']} in for {self.user(out)['name']}")

    # ---------- ratings ----------
    def rating(self, qid, uid, season=None, lid=None):
        """(mmr, sigma), worked out from earlier play if this season has none yet."""
        uid = str(uid)
        q = self._one("SELECT * FROM queues WHERE id=?", qid)
        season = season or q["season"]
        row = self._one("SELECT mmr, sigma, season FROM ratings WHERE queue_id=? AND user_id=? AND season<=? "
                        "ORDER BY season DESC LIMIT 1", lid or q["ladder"], uid, season)
        if row and row["season"] == season:
            return row["mmr"], row["sigma"]
        cfg = json.loads(q["config"])
        if row:  # soft reset: keep the rating, be less sure of it
            mmr, sigma = row["mmr"], max(row["sigma"], SIGMA_RESET)
        else:
            mmr, sigma = float(cfg["start_mmr"]), SIGMA_START
        if not row or row["season"] < season - 1:
            mmr = max(mmr, self._predicted(q, cfg, uid))
        return mmr, sigma

    def _predicted(self, q, cfg, uid):
        """Average rating in comparable queues with 10+ games. Only ever used to raise a start."""
        found = []
        for other in self.queues():
            ocfg = json.loads(other["config"])
            if other["ladder"] == q["ladder"] or (ocfg["team_size"] == 1) != (cfg["team_size"] == 1):
                continue
            row = self._one("SELECT mmr FROM ratings WHERE queue_id=? AND season=? AND user_id=? "
                            "AND wins+losses+ties>=10", other["ladder"], other["season"], uid)
            if row:
                found.append(row["mmr"])
        return sum(found) / len(found) if found else float("-inf")

    def mmr(self, qid, uid, season=None, lid=None):
        return self.rating(qid, uid, season, lid)[0]

    def _put_rating(self, qid, season, uid, mmr, sigma):
        self._run("INSERT INTO ratings(queue_id,season,user_id,mmr,sigma,peak) VALUES(?,?,?,?,?,?) "
                  "ON CONFLICT(queue_id,season,user_id) DO UPDATE SET mmr=excluded.mmr, sigma=excluded.sigma",
                  qid, season, uid, mmr, sigma, mmr)

    def standing(self, qid, uid, season=None, lid=None):
        """What to show next to a name: rounded MMR, and a rank once placements are done."""
        q = self._one("SELECT * FROM queues WHERE id=?", qid)
        cfg, season, lid = json.loads(q["config"]), season or q["season"], lid or q["ladder"]
        row = self._one("SELECT wins+losses+ties games FROM ratings WHERE queue_id=? AND season=? AND user_id=?",
                        lid, season, str(uid))
        mmr, games = self.mmr(qid, uid, season, lid), row["games"] if row else 0
        placed = games >= cfg["placements"]
        return {"mmr": round(mmr), "placement": None if placed else [games, cfg["placements"]],
                "rank": rank_for(self.ranks(), mmr, cfg["team_size"] == 1) if placed else None}

    def _recount(self, lid, season, uid):
        """Work a player's record out again from their matches, plus whatever was imported or edited by hand."""
        hand = self._hand_edits(lid, season, uid)
        wins = losses = ties = streak = best = 0
        peak = float("-inf")
        old = self._one("SELECT * FROM imported WHERE queue_id=? AND season=? AND user_id=?", lid, season, uid)
        if old:  # carry on from the record brought over from another bot
            wins, losses, ties, streak, best = (old[k] for k in ("wins", "losses", "ties", "streak", "best_streak"))
            peak = old["peak"]

        def edited(until):
            """Streaks and peaks set by hand take over from the moment they were set."""
            nonlocal streak, best, peak
            for key in ("streak", "best_streak", "peak"):
                if key in hand and hand[key][1] < until:
                    value = hand.pop(key)[0]
                    if key == "streak":
                        streak = value
                    elif key == "best_streak":
                        best = value
                    else:
                        peak = value

        for r in self._all("SELECT m.winner, m.finished_at, p.team, p.after FROM matches m JOIN match_players p "
                           "ON p.match_id=m.id WHERE m.ladder=? AND m.season=? AND p.user_id=? AND m.phase='done' "
                           "AND p.after IS NOT NULL ORDER BY m.finished_at, m.id", lid, season, uid):
            edited(r["finished_at"])
            peak = max(peak, r["after"])
            if r["winner"] == TIE:
                ties, streak = ties + 1, 0
            elif r["winner"] == r["team"]:
                wins, streak = wins + 1, max(streak, 0) + 1
                best = max(best, streak)
            else:
                losses, streak = losses + 1, min(streak, 0) - 1
        edited(float("inf"))
        now = self._one("SELECT mmr FROM ratings WHERE queue_id=? AND season=? AND user_id=?", lid, season, uid)
        if now:
            self._run("UPDATE ratings SET wins=?,losses=?,ties=?,streak=?,best_streak=?,peak=? "
                      "WHERE queue_id=? AND season=? AND user_id=?",
                      *(max(0, n + hand.get(k, 0)) for n, k in ((wins, "wins"), (losses, "losses"), (ties, "ties"))),
                      streak, best, max(peak, now["mmr"]), lid, season, uid)
        self._emit("user", uid)

    def set_mmr(self, qid, uid, value, actor):
        with self.tx():
            q, user = self.queue(qid), self.user(uid)
            lid = q["ladder"]
            if not -100000 <= value <= 100000:
                raise QueueError("That rating is out of range.")
            self._put_rating(lid, q["season"], str(uid), float(value), self.rating(qid, uid)[1])
            self._recount(lid, q["season"], str(uid))
            self.audit(actor, f"set {user['name']} to {value} in {q['name']}")

    def import_ratings(self, qid, players, actor):
        """Bring in a leaderboard from another bot, replacing any earlier import."""
        with self.tx():
            q = self.queue(qid)
            season, qid = q["season"], q["ladder"]
            if self._one("SELECT 1 FROM matches WHERE ladder=? AND season=? AND phase NOT IN ('cancelled')",
                         qid, season):
                raise QueueError(f"{q['name']} already has matches here, and importing would overwrite them. "
                                 "Clear test matches with /testclear, or start a new season.")
            for table in ("ratings", "imported", "edits"):
                self._run(f"DELETE FROM {table} WHERE queue_id=? AND season=?", qid, season)
            for p in players:
                uid = str(p["id"])
                # Someone the bot has already met keeps their current name and picture.
                self._run("INSERT OR IGNORE INTO users(id,name) VALUES(?,?)", uid, p["name"])
                self._run("INSERT INTO imported VALUES(?,?,?,?,?,?,?,?,?)", qid, season, uid, p["wins"], p["losses"],
                          p["ties"], p["streak"], p["best_streak"], p["peak"])
                self._put_rating(qid, season, uid, p["mmr"], settled(p["wins"] + p["losses"] + p["ties"]))
                self._recount(qid, season, uid)
            self.audit(actor, f"imported {len(players)} players into {q['name']}")
            self._emit("queue", q["id"])

    def import_history(self, ladders, actor):
        """Bring in finished matches from another bot, keeping its match numbers and MMR changes.

        ladders maps a queue name to its matches, oldest first: {id, at, winner, players: [(uid, name, team, before, after)]}.
        A name with no queue here becomes an archived queue: in the history, but with no board of its own.
        """
        with self.tx():
            if self._one("SELECT 1 FROM matches WHERE phase NOT IN ('cancelled') AND json_extract(data,'$.imported') IS NULL"):
                raise QueueError("Matches have already been played here, so old ones can't be slotted in before them.")
            for m in self._all("SELECT id FROM matches WHERE json_extract(data,'$.imported') IS NOT NULL"):
                self._run("DELETE FROM match_players WHERE match_id=?", m["id"])
                self._run("DELETE FROM matches WHERE id=?", m["id"])
            # Called-off matches step aside to negative numbers so the old bot's numbers are free.
            for table, column in (("match_players", "match_id"), ("votes", "match_id"), ("dodges", "match_id"),
                                  ("transcripts", "match_id"), ("transcript_images", "match_id"), ("matches", "id")):
                self._run(f"UPDATE {table} SET {column}=-{column} WHERE {column}>0")
            changed = []
            for name, matches in ladders.items():
                q = self._one("SELECT * FROM queues WHERE lower(name)=lower(?) ORDER BY archived LIMIT 1", name)
                size = len(matches[0]["players"]) // 2
                if not q:
                    cfg = clean_config({"team_size": size, "placements": 0, "start_mmr": 1000})
                    new = self._run("INSERT INTO queues(name,config,archived,changed_at) VALUES(?,?,1,?)",
                                    self._clean_name(name), json.dumps(cfg), self.clock()).lastrowid
                    self._own_ladder(new)
                    q = self._one("SELECT * FROM queues WHERE id=?", new)
                qid, lid, season, cfg = q["id"], q["ladder"], q["season"], json.loads(q["config"])
                self._run("DELETE FROM edits WHERE queue_id=? AND season=?", lid, season)
                now, games = {}, {}
                for m in matches:
                    if cfg["team_size"] != len(m["players"]) // 2:
                        raise QueueError(f"Match #{m['id']} has the wrong number of players for {name}.")
                    self._run("INSERT INTO matches(id,queue_id,ladder,season,phase,config,data,winner,created_at,finished_at,closed) "
                              "VALUES(?,?,?,?,'done',?,?,?,?,?,1)", m["id"], qid, lid, season, json.dumps(cfg),
                              json.dumps({"imported": True, "ranked": True}), m["winner"], m["at"], m["at"])
                    for slot, (uid, who, team, before, after) in enumerate(m["players"]):
                        self._run("INSERT OR IGNORE INTO users(id,name) VALUES(?,?)", uid, who)
                        n = games.get(uid, 0)
                        self._run("INSERT INTO match_players(match_id,user_id,team,slot,ready,before,sigma_before,after,sigma_after) "
                                  "VALUES(?,?,?,?,1,?,?,?,?)", m["id"], uid, team, slot, before, settled(n), after, settled(n + 1))
                        now[uid], games[uid] = after, n + 1
                for uid, mmr in now.items():
                    old = self._one("SELECT mmr FROM ratings WHERE queue_id=? AND season=? AND user_id=?", lid, season, uid)
                    if not old or round(old["mmr"]) != round(mmr):
                        changed.append((name, self.user(uid)["name"], round(old["mmr"]) if old else None, round(mmr)))
                    # The matches now account for the record, so only the peak is still needed from the old board.
                    self._run("UPDATE imported SET wins=0, losses=0, ties=0, streak=0, best_streak=0 "
                              "WHERE queue_id=? AND season=? AND user_id=?", lid, season, uid)
                    self._put_rating(lid, season, uid, mmr, settled(games[uid]))
                    self._recount(lid, season, uid)
                self._emit("queue", qid)
            self.audit(actor, f"imported {sum(map(len, ladders.values()))} matches from the old bot")
        return changed

    def ranks(self):
        return [dict(r) for r in self._all("SELECT * FROM ranks ORDER BY min_mmr")]

    def set_ranks(self, ranks, actor):
        rows = []
        for r in ranks:
            color = str(r.get("color", ""))
            if len(color) != 7 or color[0] != "#" or any(c not in "0123456789abcdefABCDEF" for c in color[1:]):
                raise QueueError("Rank colours must look like #ffd166.")
            try:
                minimum = float(r["min_mmr"])
                duel = float(r.get("min_duel", minimum))
            except (KeyError, TypeError, ValueError):
                raise QueueError("Each rank needs a minimum rating.") from None
            name = str(r.get("name", "")).strip()[:30]
            if not name or not all(abs(v) <= 1e6 for v in (minimum, duel)):
                raise QueueError("Each rank needs a name and a sensible minimum rating.")
            rows.append((name, minimum, duel, color, str(r.get("role_id") or "")))
        with self.tx():
            self._run("DELETE FROM ranks")
            self.db.executemany("INSERT INTO ranks(name,min_mmr,min_duel,color,role_id) VALUES(?,?,?,?,?)", rows)
            self.audit(actor, "updated ranks")
            self._emit("ranks", 0)

    # ---------- timers ----------
    def tick(self):
        """Apply every timer that has run out. Called about once a second."""
        now = self.clock()
        for row in self._all("SELECT id FROM matches WHERE phase NOT IN ('done','cancelled') AND deadline<=?", now):
            try:
                with self.tx():
                    self._expire(self.match(row["id"]))
            except Exception:
                log.exception("timer failed for match %s", row["id"])
        for q in self.queues():
            try:
                self._still_there(q, now)
            except Exception:
                log.exception("the still-queueing check failed for queue %s", q["id"])

    # ---------- "do you still want to queue?" ----------
    def still_check(self, qid):
        """The check going on in a queue: when it ends, and who hasn't answered yet. None if there isn't one."""
        found = self.get_meta("still", {}).get(str(qid))
        if not found:
            return None
        here = {x["user_id"] for x in self.entries(qid)}
        return {"until": found["until"], "waiting": [u for u in found["ask"] if u in here]}

    def _save_check(self, qid, check):
        checks = self.get_meta("still", {})
        checks.pop(str(qid), None)
        self.set_meta("still", {**checks, str(qid): check} if check else checks)

    def _still_there(self, q, now):
        """Nobody joined or left for a while: ask everyone in the queue whether they still want to play, then drop who didn't answer."""
        qid, check = q["id"], self.still_check(q["id"])
        if not check:
            people = [x["user_id"] for x in self.entries(qid)]
            if people and q["changed_at"] + json.loads(q["config"])["queue_reset_seconds"] <= now:
                with self.tx():
                    self._save_check(qid, {"until": now + STILL_SECONDS, "ask": people})
                    self._emit("queue", qid)
                    self._emit("still", qid)
            return
        if check["waiting"] and now < check["until"]:
            return
        with self.tx():
            for uid in check["waiting"]:
                self._run("DELETE FROM entries WHERE queue_id=? AND user_id=?", qid, uid)
            self._save_check(qid, None)
            self._touch(qid)  # the timer starts over for whoever stayed

    def stay(self, qid, uid):
        """A player still wants to queue."""
        uid = str(uid)
        with self.tx():
            self.queue(qid)
            if not self._one("SELECT 1 FROM entries WHERE queue_id=? AND user_id=?", qid, uid):
                raise QueueError("You're not in this queue any more. Join again if you still want to play.")
            check = self.still_check(qid)
            if not check or uid not in check["waiting"]:
                return
            left = [u for u in check["waiting"] if u != uid]
            self._save_check(qid, {"until": check["until"], "ask": left} if left else None)
            if left:
                self._emit("queue", qid)
            else:
                self._touch(qid)

    def _expire(self, m):
        mid, phase = m["id"], m["phase"]
        if phase not in ACTIVE:
            return
        if phase == "ready":
            self._fail_ready(m, [p["user_id"] for p in self.players(mid) if not p["ready"]], expired=True)
        elif phase in ("teamvote", "mapvote"):
            self._close_vote(m)
        elif phase == "gather":
            self._play(mid)  # start anyway; the bot moves latecomers when they connect
        elif phase == "draft":
            free = [p["user_id"] for p in self.players(mid) if p["team"] is None]
            self._pick(m, max(free, key=lambda u: self.mmr(m["queue_id"], u)))
        elif phase == "live":
            self._close_results(mid)

    # ---------- bookkeeping for the Discord side ----------
    def matches_played(self, days=None):
        """How many matches finished, ever or in the last few days."""
        since = self.clock() - days * 86400 if days else 0
        return self._one("SELECT COUNT(*) n FROM matches WHERE phase='done' AND COALESCE(finished_at,0)>=?", since)["n"]

    def open_matches(self):
        return [r["id"] for r in self._all("SELECT id FROM matches WHERE closed=0 ORDER BY id")]

    def save_discord(self, mid, info, closed=False):
        self._run("UPDATE matches SET discord=?, closed=? WHERE id=?", json.dumps(info), int(closed), mid)

    def save_transcript(self, mid, messages, images=None):
        with self.tx():
            self._run("INSERT OR REPLACE INTO transcripts VALUES(?,?)", mid, json.dumps(messages))
            for ident, (kind, data) in (images or {}).items():
                self._run("INSERT OR REPLACE INTO transcript_images VALUES(?,?,?,?)", mid, ident, kind, data)
            self._emit("match", mid)

    def transcript(self, mid):
        self.match(mid)
        row = self._one("SELECT messages FROM transcripts WHERE match_id=?", mid)
        if not row:
            raise QueueError("There's no transcript for that match. It's saved when the match channel closes.")
        return json.loads(row["messages"])

    def transcript_image(self, mid, ident):
        return self._one("SELECT type, data FROM transcript_images WHERE match_id=? AND id=?", mid, ident)

    # ---------- read models ----------
    def queue_view(self, q):
        cfg = json.loads(q["config"])
        players = []
        for e in self.entries(q["id"]):
            players.append({**self.user_view(e["user_id"]), **self.standing(q["id"], e["user_id"]),
                            "joined_at": e["joined_at"]})
        return {"id": q["id"], "name": q["name"], "season": q["season"], "config": cfg,
                "resets_at": q["changed_at"] + cfg["queue_reset_seconds"] if players else None,  # when they're asked if they still want to play
                "check": self.still_check(q["id"]),
                "channel_id": q["channel_id"], "size": cfg["team_size"] * 2, "players": players}

    def match_view(self, m):
        cfg, data, mid = json.loads(m["config"]), json.loads(m["data"]), m["id"]
        votes = {k: {} for k in ("mmr", "team", "map", "start", "winner", "cancel", "mvp", "rematch", "scoreboard")}
        totals = self.match_games(mid) if data.get("games") else {}
        for r in self._all("SELECT * FROM votes WHERE match_id=?", mid):
            votes[r["kind"]].setdefault(r["choice"], []).append(r["user_id"])
        players = []
        for p in self.players(mid):
            done = p["after"] is not None
            view = {**self.user_view(p["user_id"]), **self.standing(m["queue_id"], p["user_id"], m["season"], m["ladder"]),
                    "game_stats": totals.get(p["user_id"]), "team": p["team"], "ready": bool(p["ready"]), "delta": None, "after": None, "sigma": None,
                    "ign": self.ign(p["user_id"])}
            if done:
                view.update(mmr=round(p["before"]), after=round(p["after"]),
                            delta=round(p["after"]) - round(p["before"]), sigma=round(p["sigma_before"] * SCALE))
            players.append(view)
        sigmas = [p["sigma"] for p in players if p["sigma"] is not None]
        skill = [None, None]
        for t in (0, 1):
            team = [p["mmr"] for p in players if p["team"] == t]
            if team:
                skill[t] = round(team_skill(team, cfg["top_weight"] / 100))
        view = {
            "id": mid, "queue_id": m["queue_id"], "season": m["season"], "phase": m["phase"], "map": m["map"],
            "queue": self._one("SELECT name FROM queues WHERE id=?", m["queue_id"])["name"],
            "winner": m["winner"], "created_at": m["created_at"], "finished_at": m["finished_at"],
            "deadline": m["deadline"], "live_at": data.get("live_at") or m["created_at"], "team_size": cfg["team_size"], "best_of": cfg["best_of"],
            "results": result_choices(cfg), "ranked": data.get("ranked", True),
            "deciding": self._open_votes(cfg) if m["phase"] == "teamvote" else [], "score": data.get("score"),
            "imported": bool(data.get("imported")), "open": len(data.get("open", [])),
            "scoreboards": json.loads(self._one("SELECT config FROM queues WHERE id=?", m["queue_id"])["config"])["scoreboards"],
            "games": [{"winner": g["winner"], "score": g["score"], "stats": g.get("stats") or {}} for g in data.get("games", [])],
            "streaks": data.get("streaks"), "replays": self.wants_replays(m, data), "reverted": m["phase"] == "cancelled" and "reverted" in data,
            "reading": data.get("reading") if m["phase"] == "live" else None,
            "voting": data.get("voting", False), "staff_needed": data.get("staff_needed", ""), "here": data.get("here", []),
            "mvp": self.mvp(mid), "rematch": data.get("rematch"), "rematch_of": data.get("rematch_of"),
            "mvp_open": m["phase"] == "done" and not data.get("imported") and m["finished_at"] + MVP_WINDOW > self.clock(),
            "rematch_open": m["phase"] == "done" and m["finished_at"] + REMATCH_WINDOW > self.clock()
            and "rematch" not in data and not data.get("imported"),
            "transcript": bool(self._one("SELECT 1 FROM transcripts WHERE match_id=?", mid)),
            "report_mode": cfg["report_mode"], "method": data.get("method"), "maps": data.get("maps", []),
            "captains": data.get("captains", []), "reason": data.get("reason", ""),
            "turn": self.draft_turn(m) if m["phase"] == "draft" else None,
            "votes": votes, "needed": len(players) // 2 + 1, "skill": skill, "players": players,
            "sigma": round(sum(sigmas) / len(sigmas)) if sigmas else None}  # how unsure of everyone it was going in, in MMR
        view["card"] = signature(view) if m["phase"] == "done" and totals else None
        return view

    def active_matches(self):
        return self._all("SELECT * FROM matches WHERE phase NOT IN ('done','cancelled') ORDER BY id DESC")

    def history(self, qid=None, uid=None, limit=20, offset=0, since=None, until=None, ids=None):
        sql = f"SELECT m.* FROM matches m WHERE m.phase='done' AND {SHOWN}"
        args = []
        if qid:
            sql += " AND m.queue_id=?"
            args.append(qid)
        if uid:
            sql += " AND EXISTS(SELECT 1 FROM match_players p WHERE p.match_id=m.id AND p.user_id=?)"
            args.append(str(uid))
        if ids is not None:
            sql += " AND m.id IN (SELECT value FROM json_each(?))"
            args.append(json.dumps(ids))
        for sign, when in ((">=", since), ("<", until)):
            if when:
                sql += f" AND m.finished_at{sign}?"
                args.append(when)
        return self._all(sql + " ORDER BY m.finished_at DESC, m.id DESC LIMIT ? OFFSET ?", *args, limit, offset)

    def match_graph(self, qid=None, uid=None, since=None, until=None, archived=True, most=1000):
        """Finished matches in brief, oldest first, for the public graph. It names no players."""
        names = {q["id"]: q["name"] for q in self._all("SELECT id, name, archived FROM queues")
                 if archived or not q["archived"]}
        rows = self.history(qid, uid, most + 1, 0, since, until)
        more, rows = len(rows) > most, [m for m in rows[:most] if m["queue_id"] in names][::-1]
        teams = {m["id"]: [] for m in rows}
        for p in self._all("SELECT match_id, user_id, team, before, after, sigma_before FROM match_players "
                           "WHERE match_id IN (SELECT value FROM json_each(?))", json.dumps(list(teams))):
            teams[p["match_id"]].append(p)
        found = []
        for m in rows:
            data, people = json.loads(m["data"]), teams[m["id"]]
            mean = lambda values: round(sum(values) / len(values)) if values else None
            change = {p["user_id"]: round(p["after"]) - round(p["before"]) for p in people if p["after"] is not None}
            me = next((p for p in people if uid and p["user_id"] == str(uid)), None)
            found.append({
                "id": m["id"], "queue": m["queue_id"], "at": m["finished_at"], "winner": m["winner"],
                "score": data.get("score"),
                # Matches from an old bot only have the time they ended.
                "minutes": None if data.get("imported") else round((m["finished_at"] - m["created_at"]) / 60),
                "mmr": [mean([p["before"] for p in people if p["team"] == t and p["before"] is not None]) for t in (0, 1)],
                "swing": mean([abs(c) for c in change.values()]),
                "sigma": mean([p["sigma_before"] * SCALE for p in people if p["after"] is not None]),
                "team": me["team"] if me else None, "change": change.get(str(uid)) if me else None})
        return {"matches": found, "more": more, "players": len({p["user_id"] for t in teams.values() for p in t}),
                "queues": {str(m["queue_id"]): names[m["queue_id"]] for m in rows}}

    def leaderboard(self, qid, season=None, limit=-1):
        """Everyone who has played this season, best first. A limit of -1 is no limit."""
        q = self.queue(qid)
        lid = q["ladder"]
        rows = self._all("SELECT * FROM ratings WHERE queue_id=? AND season=? AND wins+losses+ties>0 "
                         "ORDER BY wins+losses+ties>=? DESC, mmr DESC, wins DESC, user_id LIMIT ?", lid,
                         season or q["season"], json.loads(q["config"])["placements"], limit)
        day = self._past_day(lid, season or q["season"])
        return [{**self.user_view(r["user_id"]), **self._stats(qid, r), "position": i,
                 "day": day.get(r["user_id"], {"start": round(r["mmr"]), "change": 0, "points": []})}
                for i, r in enumerate(rows, 1)]

    def _past_day(self, qid, season):
        """Each player's MMR through the last 24 hours: where it started, then after every match."""
        found = {}
        for r in self._all("SELECT p.user_id, p.before, p.after, m.finished_at FROM matches m JOIN match_players p "
                           "ON p.match_id=m.id WHERE m.ladder=? AND m.season=? AND m.phase='done' "
                           "AND p.after IS NOT NULL AND m.finished_at>? ORDER BY m.finished_at, m.id",
                           qid, season, self.clock() - 86400):
            day = found.setdefault(r["user_id"], {"start": round(r["before"]), "change": 0, "points": []})
            day["points"].append([r["finished_at"], round(r["after"]), round(r["after"]) - round(r["before"])])
            day["change"] = round(r["after"]) - day["start"]
        return found

    def _stats(self, qid, r):
        games = r["wins"] + r["losses"] + r["ties"]
        return {**self.standing(qid, r["user_id"], r["season"], r["queue_id"]), "peak": round(r["peak"]), "sigma": round(r["sigma"] * SCALE),
                "wins": r["wins"], "losses": r["losses"], "ties": r["ties"], "games": games,
                "win_rate": round(100 * r["wins"] / games) if games else 0,
                "streak": r["streak"], "best_streak": r["best_streak"]}

    def profile(self, uid):
        self.user(uid)
        queues = []
        for q in self.queues():
            row = self._one("SELECT * FROM ratings WHERE queue_id=? AND season=? AND user_id=?",
                            q["ladder"], q["season"], str(uid))
            if not row:
                continue
            points = self._all("SELECT m.id, m.finished_at, round(p.after) after, round(p.after)-round(p.before) delta, "
                               "CASE m.winner WHEN -1 THEN 0 WHEN p.team THEN 1 ELSE -1 END won FROM matches m JOIN match_players p "
                               "ON p.match_id=m.id WHERE m.ladder=? AND m.season=? AND p.user_id=? "
                               "AND m.phase='done' AND p.after IS NOT NULL ORDER BY m.finished_at, m.id", q["ladder"], q["season"], str(uid))
            board = self.leaderboard(q["id"])
            spot = next((p for p in board if p["id"] == str(uid)), None)
            queues.append({"id": q["id"], "name": q["name"], "season": q["season"], **self._stats(q["id"], row),
                           "game_stats": self.season_games(q["ladder"], q["season"]).get(str(uid)),
                           "position": spot and spot["position"], "day": spot and spot["day"],
                           "climb": self.climb(q["id"], row["mmr"], uid) if spot and spot["rank"] else None,
                           "matchups": self._matchups(q["ladder"], q["season"], str(uid)),
                           "mvps": self.mvps(q["ladder"], q["season"], str(uid)),
                           "graph": [dict(p) for p in points]})
        return {**self.user_view(uid), "ign": self.ign(uid), "queues": queues}

    def player_cards(self, m):
        """This season's highlights for everyone in a match, with how much their games vary.

        Consistency is 100 minus how far, on average, someone's score in a game lands from their own average score,
        as a percentage of that average. It needs a few games with replays to mean anything."""
        lid, season, ids = m["ladder"], m["season"], [p["user_id"] for p in self.players(m["id"])]
        rows = {r["user_id"]: r for r in self._all("SELECT * FROM ratings WHERE queue_id=? AND season=?", lid, season)}
        scores, totals = {}, self.season_games(lid, season)
        for r in self._all("SELECT g.user_id, g.score FROM game_stats g JOIN matches m ON m.id=g.match_id "
                           "WHERE m.phase='done' AND m.ladder=? AND m.season=?", lid, season):
            scores.setdefault(r["user_id"], []).append(r["score"])
        played, found = sum(t["games"] for t in totals.values()), {}
        for uid in ids:
            r, mine, t = rows.get(uid), scores.get(uid, []), totals.get(uid)
            games = r["wins"] + r["losses"] + r["ties"] if r else 0
            usual = sum(mine) / len(mine) if mine else 0
            swing = sum(abs(x - usual) for x in mine) / len(mine) / usual if usual else 0
            found[uid] = {
                "games": games, "win_rate": round(100 * r["wins"] / games) if games else 0,
                "streak": r["streak"] if r else 0, "best_streak": r["best_streak"] if r else 0,
                "mvps": self.mvps(lid, season, uid), "replays": len(mine),
                "avg": {**{k: round(t[k] / t["games"], 2) for k in self.COUNTS}, "score": round(usual)} if t else None,
                "consistency": max(0, round(100 * (1 - swing))) if len(mine) >= CARD_GAMES and usual else None}
        return {"field": {k: sum(t[k] for t in totals.values()) / played for k in self.COUNTS} if played else {}, "players": found}

    def calculate(self, qid, blue, orange, games=100):
        """What each result would do to two made-up teams whose players have all played this many matches."""
        q = self.queue(qid)
        cfg, teams = json.loads(q["config"]), []
        for name, text in ((TEAMS[0], blue), (TEAMS[1], orange)):
            try:
                team = [float(x) for x in str(text).replace(",", " ").split()]
            except ValueError:
                team = []
            if not 1 <= len(team) <= 8 or any(x != x or abs(x) > 100000 for x in team):
                raise QueueError(f"Give {name} one to eight MMRs, separated by commas.")
            teams.append([(x, settled(max(0, games))) for x in team])
        outcomes = []
        for label, scores in ((f"{TEAMS[0]} wins", (1, 0)), (f"{TEAMS[1]} wins", (0, 1))):
            after = update(teams, scores, cfg["mmr_change"], cfg["top_weight"] / 100, cfg["mmr_variance"], cfg["mmr_static"])
            outcomes.append((label, [[(round(x), round(max(min(cfg["mmr_floor"], x), y)) - round(x)) for (x, _), (y, _) in zip(a, b)]
                                     for a, b in zip(teams, after)]))
        return {"queue": q["name"], "outcomes": outcomes}

    def _matchups(self, qid, season, uid):
        """Record alongside and against everyone this player has met, most matches first."""
        found = {}
        for r in self._all(
                "SELECT b.user_id, a.team=b.team same, count(*) games, sum(m.winner=a.team) wins, "
                "sum(m.winner=1-a.team) losses FROM match_players a JOIN match_players b ON b.match_id=a.match_id "
                "AND b.user_id<>a.user_id JOIN matches m ON m.id=a.match_id AND m.phase='done' AND m.ladder=? "
                "AND m.season=? WHERE a.user_id=? AND a.after IS NOT NULL GROUP BY b.user_id, same", qid, season, uid):
            blank = {"games": 0, "wins": 0, "losses": 0}
            row = found.setdefault(r["user_id"], {**self.user_view(r["user_id"]), "with": blank, "vs": blank})
            row["with" if r["same"] else "vs"] = {k: r[k] for k in blank}
        return sorted(found.values(), key=lambda p: (-p["with"]["games"] - p["vs"]["games"], p["name"].lower()))

    def behind(self, uid, qid):
        """What the player page needs to list the matches behind a number: who else was in each rated match this
        season, whether this player was its MVP, and their game stats. {match id: {...}}"""
        q, uid, found = self.queue(qid), str(uid), {}
        for r in self._all("SELECT a.match_id, a.team=b.team same, b.user_id FROM match_players a JOIN match_players b "
                           "ON b.match_id=a.match_id AND b.user_id<>a.user_id JOIN matches m ON m.id=a.match_id "
                           "WHERE m.phase='done' AND m.ladder=? AND m.season=? AND a.user_id=? AND a.after IS NOT NULL",
                           q["ladder"], q["season"], uid):
            row = found.setdefault(r["match_id"], {"with": [], "vs": [], "mvp": False, "stats": None})
            row["with" if r["same"] else "vs"].append(r["user_id"])
        ids = json.dumps(list(found))
        for r in self._all("SELECT DISTINCT match_id FROM votes WHERE kind='mvp' AND choice=? "
                           "AND match_id IN (SELECT value FROM json_each(?))", uid, ids):
            found[r["match_id"]]["mvp"] = self.mvp(r["match_id"]) == uid
        for r in self._all(f"SELECT match_id, count(*) games, {', '.join(f'sum({k}) {k}' for k in self.COUNTS)} "
                           "FROM game_stats WHERE user_id=? AND match_id IN (SELECT value FROM json_each(?)) "
                           "GROUP BY match_id", uid, ids):
            found[r["match_id"]]["stats"] = {k: r[k] for k in ("games", *self.COUNTS)}
        return found

    def compare(self, a, b):
        """How two players do on the same team, and against each other."""
        a, b = str(a), str(b)
        if a == b:
            raise QueueError("Choose two different players.")
        out = {"players": [self.profile(a), self.profile(b)], "together": {"games": 0, "wins": 0},
               "against": {"games": 0, "wins": [0, 0]}}
        for r in self._all("SELECT x.team a, y.team b, m.winner FROM matches m "
                           "JOIN match_players x ON x.match_id=m.id AND x.user_id=? "
                           "JOIN match_players y ON y.match_id=m.id AND y.user_id=? "
                           "WHERE m.phase='done' AND x.after IS NOT NULL", a, b):
            if r["a"] == r["b"]:
                out["together"]["games"] += 1
                out["together"]["wins"] += r["winner"] == r["a"]
            else:
                out["against"]["games"] += 1
                for i, team in enumerate((r["a"], r["b"])):
                    out["against"]["wins"][i] += r["winner"] == team
        return out

    def activity(self, days=30):
        """What the staff activity page is drawn from. Times are grouped in the viewer's own timezone."""
        since = self.clock() - days * 86400
        done = self._all(f"SELECT m.queue_id, m.finished_at FROM matches m WHERE m.phase='done' AND m.finished_at>=? "
                         f"AND {SHOWN} ORDER BY m.finished_at", since)
        players = self._all("SELECT p.user_id, count(*) n FROM match_players p JOIN matches m ON m.id=p.match_id "
                            f"WHERE m.phase='done' AND m.finished_at>=? AND {SHOWN} GROUP BY p.user_id ORDER BY n DESC, p.user_id",
                            since)
        return {"days": days, "matches": [[r["queue_id"], r["finished_at"]] for r in done],
                "cancelled": self._one("SELECT count(*) n FROM matches WHERE phase='cancelled' AND created_at>=?",
                                       since)["n"],
                "players": len(players), "active": [{**self.user_view(r["user_id"]), "games": r["n"]}
                                                    for r in players[:10]],
                "queues": [{"id": q["id"], "name": q["name"], "players": [
                    {k: p[k] for k in ("id", "name", "avatar", "mmr")} for p in self.leaderboard(q["id"])]}
                           for q in self.queues()]}

    def top_rank(self, uid):
        """Best current rank across queues; decides the Discord rank role."""
        ranks = [self.standing(q["id"], uid)["rank"] for q in self.queues()]
        return max((r for r in ranks if r), key=lambda r: r["level"], default=None)

    def audit_log(self, limit=50):
        # Players are numbers. Any other name is a change made by hand with a script, which so far only Claude has done.
        who = lambda a: "The bot" if a == "system" else self.user_view(a)["name"] if a.isdigit() else "Claude"
        return [{"at": r["at"], "action": r["action"], "actor": who(r["actor"])}
                for r in self._all("SELECT * FROM audit ORDER BY id DESC LIMIT ?", limit)]
