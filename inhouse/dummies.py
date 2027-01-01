"""Stand-in players for the demo and for testing on a real server with /testfill."""
import json
import random
import time

from .engine import QueueError, result_choices

NAMES = ["You", "Marlow", "Biscuit", "Tenpin", "Juno", "Sprocket", "Odette", "Kestrel", "Pickle", "Rooster",
         "Wren", "Domino", "Fig", "Halyard", "Mox", "Quill"]
# Real Discord IDs are 17 digits or more, so these can never clash with a person.
TEST_IDS = {str(1000 + i): f"🤖 {name}" for i, name in enumerate(NAMES[1:], 1)}


def is_test_id(uid):
    return str(uid) in TEST_IDS


class Dummies:
    """Players who ready up, draft and vote by themselves, copying real players' votes."""
    simulate_voice = False  # on a real server the bot sees who is in voice

    def __init__(self, engine):
        self.engine = engine
        self.rng = random.Random()

    def is_dummy(self, uid):
        return is_test_id(uid)

    def fill_test(self, qid):
        """Fill a queue's open spots. Returns how many joined."""
        e, added = self.engine, 0
        q = e.queue_view(e.queue(qid))
        need = q["size"] - len(q["players"])
        waiting = {p["id"] for p in q["players"]}
        free = [u for u in TEST_IDS if u not in waiting and not e.active_match_of(u)]
        if len(free) < need:
            raise QueueError("The test players are busy. Finish their match or run /testclear.")
        with e.tx():
            for uid in self.rng.sample(free, need):
                e.upsert_user(uid, TEST_IDS[uid])
                e.unban_quietly(uid)
                e.join(qid, uid)
                added += 1
        return added

    def step(self):
        """Fake players act now and then. They copy whatever real players vote."""
        e = self.engine
        for m in e.history(limit=3):  # go along with a rematch, and pick an MVP
            view = e.match_view(m)
            asked = set(view["votes"]["rematch"].get("yes", []))
            voted = {u for voters in view["votes"]["mvp"].values() for u in voters}
            for p in view["players"]:
                try:
                    if not self.is_dummy(p["id"]) or self.rng.random() > 0.35 or time.time() - m["finished_at"] > 1800:
                        continue
                    if view["rematch_open"] and any(not self.is_dummy(u) for u in asked) and p["id"] not in asked:
                        e.vote_rematch(m["id"], p["id"])
                    if p["id"] not in voted:
                        e.vote_mvp(m["id"], p["id"], self.rng.choice([x["id"] for x in view["players"] if x != p]))
                except QueueError:
                    pass
        for m in e.active_matches():
            ids = [p["user_id"] for p in e.players(m["id"])]
            people = [u for u in ids if not self.is_dummy(u)]
            if len(people) == len(ids):
                continue
            if m["phase"] == "gather":
                if not self.simulate_voice:
                    continue
                # Stand in for people joining the voice channel.
                here = json.loads(m["data"]).get("here", [])
                e.arrive(m["id"], [u for u in ids if u in here or self.rng.random() < 0.3])
                continue
            for uid in ids:
                if not self.is_dummy(uid) or self.rng.random() > 0.35:
                    continue
                try:
                    self._act(e.match(m["id"]), uid, people)
                except QueueError:
                    pass

    def _act(self, m, uid, people):
        e, mid, phase = self.engine, m["id"], m["phase"]
        votes = {k: dict(e._all("SELECT user_id, choice FROM votes WHERE match_id=? AND kind=?", mid, k))
                 for k in ("mmr", "team", "map", "winner", "cancel")}
        if phase == "ready":
            e.ready(mid, uid)
        elif phase == "draft" and e.draft_turn(m) == uid:
            free = [p["user_id"] for p in e.players(mid) if p["team"] is None]
            e.pick(mid, uid, self.rng.choice(free))
        elif phase == "teamvote":
            for kind in e.match_view(m)["deciding"]:
                lead = next((votes[kind][p] for p in people if p in votes[kind]), None)
                if not people and kind != "mmr" and uid not in votes[kind]:
                    lead = self.rng.choice(e._choices(m, kind))
                if lead is not None and votes[kind].get(uid) != lead:
                    e.vote(mid, uid, kind, lead)
                    return
        elif phase == "mapvote" and uid not in votes["map"]:
            e.vote(mid, uid, "map", self.rng.choice(json.loads(m["data"])["maps"]))
        elif phase == "live":
            for kind in ("winner", "cancel"):
                lead = next((votes[kind][p] for p in people if p in votes[kind]), None)
                if not people and kind == "winner" and self.rng.random() < 0.05:
                    lead = next(iter(votes[kind].values()), self.rng.choice(result_choices(json.loads(m["config"]))))
                if lead is not None and votes[kind].get(uid) != lead:
                    e.vote(mid, uid, kind, lead)
                    return
