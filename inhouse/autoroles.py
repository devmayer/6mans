"""Discord roles the bot hands out by itself, and MMR in nicknames. Mixed into Engine; the bot applies the results."""
import re

from .rules import ACTIVE, QueueError

KINDS = {"inqueue": "in a queue", "ingame": "in a match", "banned": "banned from queueing",
         "top": "at these leaderboard places", "mmr": "between these MMRs"}


class AutoRoles:
    def auto_roles(self):
        return [dict(r) for r in self._all("SELECT * FROM auto_roles ORDER BY kind, queue_id, first, id")]

    def add_auto_role(self, kind, role_id, qid, first, last, name, actor):
        with self.tx():
            if kind not in KINDS:
                raise QueueError("Pick what the role is for.")
            if qid:
                self.queue(qid)
            if kind == "top" and not 1 <= first <= last <= 1000:
                raise QueueError("Places start at 1, and the last can't come before the first.")
            if kind == "mmr" and first > last:
                raise QueueError("The highest MMR can't be below the lowest.")
            if self._one("SELECT count(*) n FROM auto_roles")["n"] >= 50:
                raise QueueError("That's 50 automatic roles, which is the most there can be.")
            self._run("INSERT INTO auto_roles(kind,role_id,queue_id,first,last) VALUES(?,?,?,?,?) "
                      "ON CONFLICT(kind,role_id,queue_id) DO UPDATE SET first=excluded.first, last=excluded.last",
                      kind, str(role_id), qid or 0, first, last)
            self.audit(actor, f"set {name} as the role for players {KINDS[kind]}")
            self._emit("autoroles", 0)

    def remove_auto_role(self, role_id, name, actor):
        with self.tx():
            if not self._run("DELETE FROM auto_roles WHERE role_id=?", str(role_id)).rowcount:
                raise QueueError("I don't hand out that role.")
            self.audit(actor, f"stopped handing out {name}")
            self._emit("autoroles", 0)

    def wanted_roles(self):
        """{(role id, user id)} for everyone who should have an automatic role right now."""
        want = set()
        for r in self.auto_roles():
            queues = [q["id"] for q in self.queues() if r["queue_id"] in (0, q["id"])]
            who = []
            if r["kind"] == "banned":
                who = [b["id"] for b in self.bans()]
            elif r["kind"] == "inqueue":
                who = [x["user_id"] for q in queues for x in self.entries(q)]
            elif r["kind"] == "ingame":
                who = [u for m in self.active_matches() if m["queue_id"] in queues for u in self._ids(m["id"])]
            elif r["kind"] == "top":
                who = [p["id"] for q in queues for p in self.leaderboard(q, limit=r["last"]) if p["position"] >= r["first"]]
            elif r["kind"] == "mmr":
                who = [p["id"] for q in queues for p in self.leaderboard(q) if r["first"] <= p["mmr"] <= r["last"]]
            want |= {(r["role_id"], u) for u in who}
        return want

    def role_holders(self):
        return {(r["role_id"], r["user_id"]) for r in self._all("SELECT * FROM role_holders")}

    def hold_role(self, role_id, uid, has):
        self._run("INSERT OR IGNORE INTO role_holders VALUES(?,?)" if has
                  else "DELETE FROM role_holders WHERE role_id=? AND user_id=?", role_id, uid)

    # ---------- MMR in names ----------
    def set_name_format(self, qid, text, front, actor):
        """Show a queue's MMR in everyone's nickname, or stop if qid is None."""
        with self.tx():
            if qid is None:
                if not self.get_meta("nick"):
                    raise QueueError("MMR in names is already off.")
                self._run("DELETE FROM meta WHERE key='nick'")
                self.audit(actor, "turned off MMR in names")
            else:
                text = " ".join(str(text).split())
                if not ("{mmr}" in text or "{rank}" in text) or len(text) > 16:
                    raise QueueError("The format needs {mmr} or {rank} in it, and can be 16 characters at most. "
                                     "For example: [{mmr}]")
                self.set_meta("nick", {"queue": qid, "format": text, "front": bool(front)})
                self.audit(actor, f"turned on MMR in names for {self.queue(qid)['name']}")
            self._emit("ranks", 0)

    def name_tag(self, uid):
        """The bit to add to someone's name, or None."""
        cfg = self.get_meta("nick")
        q = cfg and self._one("SELECT * FROM queues WHERE id=? AND archived=0", cfg["queue"])
        if not q or not self._one("SELECT 1 FROM ratings WHERE queue_id=? AND season=? AND user_id=? AND wins+losses+ties>0",
                                  q["ladder"], q["season"], str(uid)):
            return None
        s = self.standing(q["id"], uid)
        rank = s["rank"]["name"] if s["rank"] else "Placing"
        return cfg["format"].replace("{mmr}", str(s["mmr"])).replace("{rank}", rank)[:24]

    def nickname(self, uid):
        """What the bot last changed someone's name to: {original, shown} or None."""
        row = self._one("SELECT original, shown FROM nicknames WHERE user_id=?", str(uid))
        return dict(row) if row else None

    def save_nickname(self, uid, original, shown):
        if shown is None:
            self._run("DELETE FROM nicknames WHERE user_id=?", str(uid))
        else:
            self._run("INSERT OR REPLACE INTO nicknames VALUES(?,?,?)", str(uid), original, shown)

    def is_tagged(self, uid, nick):
        """Whether a nickname is still the one the bot gave, going by its numbers changing at most."""
        row = self.nickname(uid)
        if not row or not isinstance(nick, str):
            return False
        same = lambda text: re.sub(r"-?\d+", "0", text)
        return nick == row["shown"] or same(nick) == same(row["shown"])

    # ---------- finding a match by its channel ----------
    def match_here(self, channel_id):
        return self._one("SELECT * FROM matches WHERE closed=0 AND json_extract(discord,'$.text')=? ORDER BY id DESC LIMIT 1",
                         str(channel_id))
