"""Numbers worked out from finished matches: rank progress, the weekly recap, when queues fill, and how fair teams are."""
import json
from math import ceil
from collections import Counter, defaultdict
from itertools import combinations

from .rating import rank_icon, win_chance
from .rules import TIE

DUO_LEAST = 3  # matches together before two people count as a duo
SEASON_DUO_LEAST = 5  # the same over a whole season


def climb(ranks, mmr, duel, gain=9):
    """How far along the ranks an MMR is. gain is what a win is usually worth. "at" goes from 0 at the first rank to 1 at the last, with every rank the same length."""
    if len(ranks) < 2:
        return None
    key = "min_duel" if duel else "min_mmr"
    ranks = sorted(ranks, key=lambda r: r[key])
    starts, now = [r[key] for r in ranks], round(mmr)
    i = max((i for i, s in enumerate(starts) if mmr >= s), default=0)
    top = i == len(ranks) - 1
    # The first rank starts at 0, far below anyone, so only its last 100 count as progress.
    low = max(starts[0], starts[1] - 100) if i == 0 else starts[i]
    part = 0 if top else max(0, min(1, (mmr - low) / ((starts[i + 1] - low) or 1)))
    return {"at": round((i + part) / (len(ranks) - 1), 4), "level": i, "mmr": now,
            "next": None if top else ranks[i + 1]["name"], "left": 0 if top else max(1, round(starts[i + 1]) - now),
            "over": max(0, now - round(starts[i])), "wins": 0 if top else ceil(max(1, round(starts[i + 1]) - now) / max(1, gain)),
            "ranks": [{"name": r["name"], "icon": rank_icon(r["name"]), "color": r["color"], "from": round(r[key])} for r in ranks]}


def wins_text(c):
    return f"about {c['wins']} win{'' if c['wins'] == 1 else 's'}"


def climb_text(c):
    """Like "38 MMR to A, about 5 wins"."""
    if not c:
        return ""
    return f"{c['left']} MMR to {c['next']}, {wins_text(c)}" if c["next"] else f"Top rank, {c['over']} MMR above where {c['ranks'][-1]['name']} starts"


def _best(scores, most=3):
    """(highest value, who has it), with ties shared by up to a few people."""
    if not scores:
        return None
    top = max(scores.values())
    return top, sorted(k for k, v in scores.items() if v == top)[:most]


class Insights:
    def climb(self, qid, mmr, uid=None):
        """Their last ten wins say what a win is worth to them. With under three, the queue's latest wins do, and before those its own setting."""
        q = self._one("SELECT ladder, season, config FROM queues WHERE id=?", qid)
        cfg = json.loads(q["config"])

        def worth(who, most):
            ups = [r["up"] for r in self._all(
                "SELECT round(p.after)-round(p.before) up FROM matches m JOIN match_players p ON p.match_id=m.id WHERE m.ladder=? AND m.season=? "
                f"AND m.phase='done' AND m.winner=p.team AND p.after>p.before {'AND p.user_id=?' if who else ''} ORDER BY m.finished_at DESC LIMIT {most}",
                q["ladder"], q["season"], *([str(who)] if who else []))]
            return sum(ups) / len(ups) if len(ups) > 2 else None
        return climb(self.ranks(), mmr, cfg["team_size"] == 1, uid and worth(uid, 10) or worth(None, 60) or cfg["mmr_change"])

    def own_ranks(self, uid):
        """Someone's MMR and rank progress in each queue they've played this season."""
        found = {}
        for q in self.queues():
            if self._one("SELECT 1 FROM ratings WHERE queue_id=? AND season=? AND user_id=? AND wins+losses+ties>0",
                         q["ladder"], q["season"], str(uid)):
                spot = self.standing(q["id"], uid)
                found[q["id"]] = {"mmr": spot["mmr"], "placement": spot["placement"],
                                  "climb": self.climb(q["id"], self.mmr(q["id"], uid), uid) if spot["rank"] else None}
        return found

    def _real(self, since, until=None, phase="done"):
        """Matches made here since then, oldest first, with their players. Leaves out imports and test players."""
        from .dummies import is_test_id
        when = "finished_at" if phase == "done" else "created_at"
        rows = self._all(f"SELECT * FROM matches WHERE phase=? AND {when}>=? AND {when}<? "
                         "AND json_extract(data,'$.imported') IS NULL ORDER BY finished_at, id",
                         phase, since, until or self.clock() + 1)
        people = defaultdict(list)
        for p in self._all("SELECT * FROM match_players WHERE match_id IN (SELECT value FROM json_each(?))",
                           json.dumps([m["id"] for m in rows])):
            people[p["match_id"]].append(p)
        return [(m, people[m["id"]]) for m in rows if not any(is_test_id(p["user_id"]) for p in people[m["id"]])]

    def _chance(self, m, people):
        """Blue Team's chance to win going in, or None if the match wasn't rated."""
        teams = [[(p["before"], p["sigma_before"]) for p in people if p["team"] == t] for t in (0, 1)]
        if not all(teams) or any(None in x for t in teams for x in t):
            return None
        cfg = json.loads(m["config"])
        return win_chance(teams, cfg["top_weight"] / 100, cfg["mmr_variance"])

    def fills(self, days=60):
        """When each open queue filled up, for the best times grid. Names nobody."""
        since, found = self.clock() - days * 86400, []
        for phase in ("done", "cancelled"):
            found += [[m["queue_id"], m["created_at"]] for m, _ in self._real(since, phase=phase) if m["created_at"] >= since]
        queues = {q["id"]: q["name"] for q in self.queues()}
        return {"days": days, "queues": queues, "fills": sorted((f for f in found if f[0] in queues), key=lambda f: f[1])}

    def recap(self, since, until):
        """The week's highlights, or None if nothing was played."""
        rows = [(m, p) for m, p in self._real(since, until) if m["queue_id"] in {q["id"] for q in self.queues()}]
        if not rows:
            return None
        names = {q["id"]: q["name"] for q in self.queues()}
        return {**self._highlights(rows, lambda m: m["queue_id"], DUO_LEAST), "names": names}

    def _highlights(self, rows, where, least):
        """The best of some matches. where(match) says which MMR they moved; duos need at least this many matches together."""
        gained, played, duos, runs, best_run = Counter(), Counter(), defaultdict(lambda: [0, 0]), Counter(), {}
        upset = None
        for m, people in rows:
            for p in people:
                played[p["user_id"]] += 1
            if any(p["after"] is None for p in people):
                continue
            for p in people:
                key = where(m), p["user_id"]
                gained[key] += round(p["after"]) - round(p["before"])
                runs[key] = runs[key] + 1 if p["team"] == m["winner"] else 0
                best_run[key] = max(best_run.get(key, 0), runs[key])
            for t in (0, 1):
                for a, b in combinations(sorted(p["user_id"] for p in people if p["team"] == t), 2):
                    duos[a, b][0] += m["winner"] == t
                    duos[a, b][1] += 1
            blue = self._chance(m, people) if m["winner"] != TIE else None
            chance = blue if m["winner"] == 0 else None if blue is None else 1 - blue
            if chance is not None and chance < .5 and (not upset or chance < upset["chance"]):
                upset = {"match": m["id"], "queue": m["queue_id"], "chance": chance, "team": m["winner"],
                         "players": [p["user_id"] for p in people if p["team"] == m["winner"]]}
        known = [(pair, w, n) for pair, (w, n) in duos.items() if n >= least and w]
        duo = max(known, key=lambda d: (d[1] / d[2], d[1]), default=None)
        gain, run = _best(gained), _best(best_run)
        return {"matches": len(rows), "players": len(played), "gained": gain if gain and gain[0] > 0 else None,
                "played": _best(played), "streak": run if run and run[0] > 1 else None, "upset": upset,
                "duo": duo and {"players": duo[0], "wins": duo[1], "games": duo[2]}}

    def season_wrap(self, qid, season):
        """How a season ended: the final top 3 and its awards, or None if nobody played it.
        It's worked out from the matches each time, so a corrected result corrects this too."""
        q, board = self.queue(qid), self.leaderboard(qid, season)
        if not board:
            return None
        rows = [(m, p) for m, p in self._real(0) if m["ladder"] == q["ladder"] and m["season"] == season]
        best = self._highlights(rows, lambda m: 0, SEASON_DUO_LEAST)
        people = lambda found: found and [found[0], [self.user_view(u) for _, u in found[1]]]
        run = _best({p["id"]: p["best_streak"] for p in board if p["best_streak"] > 1})
        duo = best["duo"]
        return {"season": season, "players": len(board), "matches": self._one(
                    "SELECT count(*) n FROM matches WHERE ladder=? AND season=? AND phase='done'", q["ladder"], season)["n"],
                "top": [{k: p[k] for k in ("id", "name", "avatar", "mmr", "rank", "wins", "losses", "ties")} for p in board if p["rank"]][:3],
                "gained": people(best["gained"]), "duo": duo and {**duo, "players": [self.user_view(u) for u in duo["players"]]},
                "streak": run and [run[0], [self.user_view(u) for u in run[1]]]}

    def champions(self, qid):
        """Who finished first in each past season, newest first."""
        now, found = self.queue(qid)["season"], []
        for season in range(now - 1, 0, -1):
            first = next((p for p in self.leaderboard(qid, season, 1) if p["rank"]), None)
            if first:
                found.append({"season": season, **{k: first[k] for k in ("id", "name", "avatar", "mmr")}})
        return found

    def fairness(self, days=30):
        """For staff: how often the favored team wins against how often it should, why matches were called off,
        and how long queues took to fill."""
        since, seen, waits = self.clock() - days * 86400, [], defaultdict(list)
        for m, people in self._real(since):
            blue = self._chance(m, people)
            if blue is not None and m["winner"] != TIE and abs(blue - .5) > 1e-9:
                seen.append((max(blue, 1 - blue), (blue > .5) == (m["winner"] == 0)))
            if waited := json.loads(m["data"]).get("waited"):
                waits[m["queue_id"]].append(waited)
        groups = []
        for low, high in ((.5, .55), (.55, .6), (.6, .7), (.7, 1.01)):
            some = [x for x in seen if low <= x[0] < high]
            if some:
                groups.append({"from": round(100 * low), "to": min(100, round(100 * high)), "matches": len(some),
                               "expected": round(100 * sum(p for p, _ in some) / len(some)),
                               "won": round(100 * sum(w for _, w in some) / len(some))})
        reasons = Counter()
        for m, people in self._real(since, phase="cancelled"):
            data = json.loads(m["data"])
            reasons[data.get("reason") or "No reason saved"] += 1
            if waited := data.get("waited"):
                waits[m["queue_id"]].append(waited)
        names = {q["id"]: q["name"] for q in self._all("SELECT id, name FROM queues")}
        count, luck = len(seen), sum(p * (1 - p) for p, _ in seen) ** .5
        expected, won = sum(p for p, _ in seen), sum(w for _, w in seen)
        return {"matches": count, "expected": round(100 * expected / count) if count else None,
                "won": round(100 * won / count) if count else None, "groups": groups,
                "off": 0 if not count or abs(won - expected) <= 2 * luck else 1 if won > expected else -1,
                "reasons": reasons.most_common(),
                "waits": [{"queue": names[q], "matches": len(w), "typical": round(sorted(w)[len(w) // 2])} for q, w in waits.items()]}

    def last_results(self, qid, uid, most=5):
        """Someone's latest rated matches in a queue this season, newest first."""
        q = self.queue(qid)
        return [dict(r) for r in self._all(
            "SELECT m.id, round(p.after)-round(p.before) delta, CASE m.winner WHEN -1 THEN 0 WHEN p.team THEN 1 ELSE -1 END won "
            "FROM matches m JOIN match_players p ON p.match_id=m.id WHERE m.ladder=? AND m.season=? AND p.user_id=? "
            "AND m.phase='done' AND p.after IS NOT NULL ORDER BY m.finished_at DESC, m.id DESC LIMIT ?",
            q["ladder"], q["season"], str(uid), most)]
