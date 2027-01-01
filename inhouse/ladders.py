"""Stats pools ("ladders"). Every queue has its own, and can use another's instead. Mixed into Engine.

ratings, imported and edits are kept per ladder (their queue_id column holds a ladder ID). A queue's own ladder
has the queue's ID; ladders made just to be shared are numbered from SHARED up.
"""
import json

from .rules import QueueError

SHARED = 1_000_000
BLENDS = ("average", "highest", "lowest", "sum", "keep")


class Ladders:
    def _add_ladders(self):
        """Bring older databases up to date. Safe to run every time."""
        for table in ("queues", "matches"):
            if "ladder" not in [c["name"] for c in self._all(f"PRAGMA table_info({table})")]:
                self._run(f"ALTER TABLE {table} ADD COLUMN ladder INTEGER")
                self._run(f"UPDATE {table} SET ladder={'id' if table == 'queues' else 'queue_id'}")
        if "linked" not in [c["name"] for c in self._all("PRAGMA table_info(queues)")]:
            self._run("ALTER TABLE queues ADD COLUMN linked INTEGER")  # the ladder staff chose, if not its own
        self._run("CREATE INDEX IF NOT EXISTS matches_ladder ON matches(ladder, season, finished_at)")
        self._run("INSERT OR IGNORE INTO ladders(id,name,season) SELECT id,'',season FROM queues")

    def _own_ladder(self, qid):
        """Give a new queue its ladder, or the server-wide one if that's on."""
        self._run("INSERT OR IGNORE INTO ladders(id,name) VALUES(?,'')", qid)
        self._point(qid)

    def _point(self, qid):
        """Work out which ladder a queue uses: the server-wide one, else the linked one, else its own."""
        linked = self._one("SELECT linked FROM queues WHERE id=?", qid)["linked"]
        lid = self.get_meta("serverwide") or linked or qid
        self._run("UPDATE queues SET ladder=?, season=(SELECT season FROM ladders WHERE id=?) WHERE id=?", lid, lid, qid)
        self._emit("queue", qid)

    def ladder_name(self, lid):
        row = self._one("SELECT l.name, q.name queue, q.archived FROM ladders l LEFT JOIN queues q ON q.id=l.id WHERE l.id=?", lid)
        if not row:
            raise QueueError("There are no stats by that name.")
        return row["name"] or row["queue"] + (" (deleted queue)" if row["archived"] else "")

    def ladders(self):
        """Every stats pool that has something in it or is in use."""
        found = []
        for r in self._all("SELECT id, season FROM ladders ORDER BY id"):
            queues = [q["name"] for q in self.queues() if q["ladder"] == r["id"]]
            count = self._one("SELECT count(*) n FROM ratings WHERE queue_id=? AND season=? AND wins+losses+ties>0",
                              r["id"], r["season"])["n"]
            if queues or count:
                found.append({"id": r["id"], "name": self.ladder_name(r["id"]), "season": r["season"],
                              "players": count, "queues": queues})
        return found

    def find_ladder(self, text, create=False):
        """A ladder by name. A name nobody uses yet can start a new, empty one."""
        text = str(text).strip()
        everything = [(r["id"], self.ladder_name(r["id"])) for r in self._all("SELECT id FROM ladders ORDER BY id")]
        for lid, name in everything:
            if text.lower() == name.lower():
                return lid
        if not create:
            raise QueueError(f"There are no stats called {text[:50]}. /managestats list shows the names in use.")
        name = self._clean_name(text)
        top = self._one("SELECT max(id) n FROM ladders")["n"] or 0
        return self._run("INSERT INTO ladders(id,name) VALUES(?,?)", max(top + 1, SHARED), name).lastrowid

    def _nobody_playing(self, qids):
        for qid in qids:
            if self._one("SELECT 1 FROM matches WHERE queue_id=? AND phase NOT IN ('done','cancelled')", qid):
                raise QueueError(f"Finish or cancel {self.queue(qid)['name']}'s active matches first.")

    def link_stats(self, qid, name, actor):
        """Make a queue use the stats called name, or its own again if that's empty."""
        with self.tx():
            q = self.queue(qid)
            if self.get_meta("serverwide"):
                raise QueueError("Server-wide stats are on, so every queue shares one leaderboard. Turn that off first.")
            lid = self.find_ladder(name, create=True) if name else qid
            if lid == q["ladder"]:
                raise QueueError(f"{q['name']} already uses those stats.")
            self._nobody_playing([qid])
            self._run("UPDATE queues SET linked=? WHERE id=?", None if lid == qid else lid, qid)
            self._point(qid)
            self.audit(actor, f"pointed {q['name']} at the {self.ladder_name(lid)} stats")
            return self.ladder_name(lid)

    def serverwide_stats(self, name, actor):
        """Put every queue on one leaderboard, or back on their own if name is empty."""
        with self.tx():
            on = self.get_meta("serverwide")
            if not name and not on:
                raise QueueError("Server-wide stats are already off.")
            self._nobody_playing([q["id"] for q in self.queues()])
            if name:
                self.set_meta("serverwide", self.find_ladder(name, create=True))
            else:
                self._run("DELETE FROM meta WHERE key='serverwide'")
            for q in self._all("SELECT id FROM queues"):
                self._point(q["id"])
            self.audit(actor, f"turned on server-wide stats ({name})" if name else "turned off server-wide stats")

    # ---------- moving stats ----------
    def ladder_board(self, lid):
        row = self._one("SELECT season FROM ladders WHERE id=?", lid)
        user = (self._one("SELECT config FROM queues WHERE ladder=? AND archived=0", lid)
                or self._one("SELECT config FROM queues WHERE id=?", lid)
                or self._one("SELECT config FROM queues ORDER BY archived, id"))
        return lid, row["season"], json.loads(user["config"])["start_mmr"], self.ladder_name(lid)

    def plan_transfer(self, source, target, how, blend="average"):
        """[(board, plan)] for copying, moving or merging one ladder's current season into another's."""
        if source == target:
            raise QueueError("Choose two different sets of stats.")
        if how not in ("copy", "move", "merge") or blend not in BLENDS:
            raise QueueError("Choose copy, move or merge.")
        here, there = self.ladder_board(source), self.ladder_board(target)
        for lid in (source, target):
            if self._one("SELECT 1 FROM matches WHERE ladder=? AND phase NOT IN ('done','cancelled')", lid):
                raise QueueError("Finish or cancel the active matches using those stats first.")
        fill, clear = [], []
        for r in self._all("SELECT user_id FROM ratings WHERE queue_id=? AND season=? AND wins+losses+ties>0", *here[:2]):
            uid, name = r["user_id"], self.user_view(r["user_id"])["name"]
            mine, old = self._numbers(here, uid), self._numbers(there, uid)
            new = dict(mine)
            if how == "merge" and old["games"]:
                a, b = old["mmr"], mine["mmr"]
                mmr = {"average": round((a + b) / 2), "highest": max(a, b), "lowest": min(a, b), "sum": a + b, "keep": a}[blend]
                new = {**{k: old[k] + mine[k] for k in ("wins", "losses", "ties", "games", "mvps")}, "mmr": mmr,
                       "peak": max(old["peak"], mine["peak"], mmr), "streak": old["streak"],
                       "best_streak": max(old["best_streak"], mine["best_streak"])}
            if new != old:
                fill.append({"id": uid, "name": name, "before": old, "after": new})
            if how == "move":
                clear.append({"id": uid, "name": name, "before": mine,
                              "after": {**dict.fromkeys(mine, 0), "mmr": here[2], "peak": here[2]}})
        if not fill and not clear:
            raise QueueError(f"There's nothing to {how} from {here[3]}.")
        return [(there, fill), *([(here, clear)] if clear else [])]

    def transfer(self, source, target, how, blend, actor):
        with self.tx():
            for board, plan in self.plan_transfer(source, target, how, blend):
                self.apply_edits(board, plan, actor, f"{how} from {self.ladder_name(source)} to {self.ladder_name(target)}")
