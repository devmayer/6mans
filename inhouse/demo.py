"""Try the portal without Discord: made-up players who queue, vote and draft."""
import json
import random
import time
from types import SimpleNamespace

from .dummies import NAMES, Dummies
from .engine import Engine, QueueError


class DemoBridge:
    def __init__(self, ident="1", name="Demo server"):
        self.ident, self.name = ident, name

    def about(self):
        return {"id": self.ident, "name": self.name, "home": self.ident == "1", "icon": "", "members": len(NAMES)}

    async def member(self, uid):
        if not uid or not uid.isdigit() or not 1 <= int(uid) <= len(NAMES):
            return None
        return {"name": NAMES[int(uid) - 1], "avatar": "", "staff": uid == "1", "roles": ["201"] if uid == "2" else []}

    async def check_roles(self, qid, uid):
        pass

    def channels(self):
        return [{"id": "101", "name": "queue-3v3"}, {"id": "102", "name": "results"}]

    def voice_channels(self):
        return [{"id": "301", "name": "Lobby"}, {"id": "302", "name": "General"}]

    def roles(self):
        return [{"id": "201", "name": "Champion"}, {"id": "202", "name": "Diamond"}]


class Demo(Dummies):
    simulate_voice = True

    def __init__(self, engine, bridge):
        super().__init__(engine)
        self.humans = {"1"}
        # A second, brand new server, to see how they're kept apart
        other = Engine(":memory:")
        self.servers = {1: SimpleNamespace(engine=engine, bridge=bridge),
                        2: SimpleNamespace(engine=other, bridge=DemoBridge("2", "Another server"))}

    def tick(self):
        self.engine.tick()
        self.servers[2].engine.tick()
        self.step()

    def find(self, ident):
        return self.servers.get(int(ident)) if str(ident).isdecimal() else None

    def is_dummy(self, uid):
        return uid not in self.humans

    def logins(self):
        return [{"id": str(i), "name": n} for i, n in enumerate(NAMES, 1)][:4]

    def fill(self, qid, human):
        self.humans.add(human)
        need = self.engine.queue_view(self.engine.queue(qid))
        for _ in range(need["size"] - len(need["players"])):
            for uid in self.rng.sample(range(1, len(NAMES) + 1), len(NAMES)):
                if str(uid) in self.humans:
                    continue
                try:
                    self.engine.join(qid, uid)
                    break
                except QueueError:
                    continue


def _games(e, mid, winner, rng):
    """Made-up stats for a finished match, as if its replays were added."""
    need = json.loads(e.match(mid)["config"])["best_of"] // 2 + 1
    results = [winner] * (need - 1) + [1 - winner] * rng.randrange(need)
    rng.shuffle(results)
    for n, won in enumerate([*results, winner]):
        lost = rng.randrange(4)
        score = [lost, lost]
        score[won] += rng.randint(1, 3)
        stats = {p["user_id"]: {"score": 0, "goals": 0, "assists": 0, "saves": rng.randrange(5), "shots": rng.randrange(3)}
                 for p in e.players(mid)}
        for team in (0, 1):
            mates = [p["user_id"] for p in e.players(mid) if p["team"] == team]
            for _ in range(score[team]):
                scorer = rng.choice(mates)
                stats[scorer]["goals"] += 1
                stats[scorer]["shots"] += 1
                if len(mates) > 1 and rng.random() < .7:
                    stats[rng.choice([u for u in mates if u != scorer])]["assists"] += 1
        for s in stats.values():
            s["score"] = 100 * s["goals"] + 50 * (s["assists"] + s["saves"]) + 10 * s["shots"] + 2 * rng.randrange(60)
        with e.tx():
            m = e.match(mid)
            e._count_game(m, json.loads(m["data"]), {
                "winner": won, "score": score, "stats": stats, "picture": f"demo:{mid}:{n}", "at": m["created_at"] + 60 + n})


def seed(path) -> Engine:
    """A database with a few weeks of made-up history."""
    clock = {"now": time.time() - 24 * 86400}
    rng = random.Random(7)
    e = Engine(path, clock=lambda: clock["now"], rng=rng)
    if not e.queues():
        strength = {}
        for i, name in enumerate(NAMES, 1):
            e.upsert_user(i, name)
            strength[str(i)] = rng.gauss(0, 1)
        maps = ["DFH Stadium", "Mannfield", "Champions Field", "Neo Tokyo", "Utopia Coliseum", "Beckwith Park"]
        voice = {"lobby_channel_id": "301", "return_channel_id": "302"}
        queues = [
            (e.create_queue("6Mans", {"team_size": 3, "map_mode": "vote", "maps": maps, **voice}, "1", "101"), 70),
            (e.create_queue("4Mans", {"team_size": 2, "team_mode": "vote", "mmr_mode": "vote", **voice}, "1"), 45),
            (e.create_queue("2Mans", {"team_size": 1, "best_of": 1}, "1"), 25)]
        rounds = [q for q, n in queues for _ in range(n)]
        rng.shuffle(rounds)
        for q in rounds:
            clock["now"] += 21 * 86400 / (len(rounds) + 1)
            size = e.queue_view(e.queue(q))["size"]
            ids = [str(i) for i in rng.sample(range(1, len(NAMES) + 1), size)]
            for uid in ids:
                e.join(q, uid)
            mid = e.active_match_of(ids[0])["id"]
            for uid in ids:
                e.ready(mid, uid)
            while e.match(mid)["phase"] != "live":
                clock["now"] += 46
                e.tick()
                e.start_now(mid)
            power = [sum(strength[p["user_id"]] for p in e.players(mid) if p["team"] == t) for t in (0, 1)]
            winner = int(rng.random() < 1 / (1 + 10 ** ((power[0] - power[1]) / 2)))
            clock["now"] += 600
            choice = str(winner)
            for uid in ids:
                if e.match(mid)["phase"] == "live":
                    e.vote(mid, uid, "winner", choice)
            if rng.random() < .6:
                _games(e, mid, winner, rng)
            e.save_discord(mid, {}, closed=True)
            say = lambda uid, text, ago, **kw: {"id": uid, "name": NAMES[int(uid) - 1], "bot": False, "avatar": "",
                                                "at": clock["now"] - ago, "edited": False, "text": text, "embeds": [],
                                                "files": [], "hidden": False, **kw}
            names = "\n".join(f"@{NAMES[int(u) - 1]}" for u in ids)
            e.save_transcript(mid, [
                say(ids[0], "", 700, name="Inhouse", bot=True, embeds=[{
                    "title": "Ready-up", "text": f"**Everyone readied up.**\n{names}", "color": 0xFF0000, "footer": "",
                    "fields": []}]),
                say(ids[0], "gl all", 590), say(ids[1], "gl, `hf`", 580), say(ids[1], "server is **USE**", 570)])
        # End just now, so the past day has something in it.
        late = time.time() - 900 - clock["now"]
        e._run("UPDATE matches SET created_at=created_at+?, finished_at=finished_at+?", late, late)
    e.clock, e.rng = time.time, random.Random()
    return e
