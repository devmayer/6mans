"""What the match list and the coach know about each game, from one player's point of view. Used here and on 6mans."""
import hashlib
import gzip
import json
import math
import struct


ON_BALL = 3  # seconds after a touch that still count as having the ball, unless someone else gets to it first


def possession(g):
    """Adds to every player: held, how much of the time their team touched the ball last, and on_ball, their own seconds on it.
    Worked out from the touches, the same way live.py does it during a match, so both can be compared."""
    hits = g.get("hits") or []
    if g.get("live") or len(hits) < 2 or len(hits[0]) != 3:
        return g
    team, goals = {p["id"]: p["team"] for p in g["players"]}, sorted(e["rt"] for e in g["events"] if e["k"] == "goal")
    held, own, n = [0.0, 0.0], {}, 0
    for (who, t, _), (_, after, _) in zip(hits, hits[1:]):
        while n < len(goals) and goals[n] < t:
            n += 1
        gap = max(0, min(after, goals[n] if n < len(goals) else after) - t)  # the clock stops at a goal
        if who in team:
            held[team[who]] += gap
            own[who] = own.get(who, 0) + min(gap, ON_BALL)
    if sum(held):
        for p in g["players"]:
            p["s"]["held"], p["s"]["on_ball"] = round(100 * held[p["team"]] / sum(held), 1), round(own.get(p["id"], 0), 1)
    return g


CONTEST = ("beaten", "whiff", "double", "giveaway")


def harmless(k, me, t, hits, team):
    """Whether a lost ball wasn't lost at all. hits: [player, seconds, how much it changed the chance of a goal]."""
    if k == "beaten" and any(h[0] == me and -0.4 <= h[1] - t <= 0.8 for h in hits):
        return True  # you got a touch too, so it was a 50/50
    theirs = next((i for i, h in enumerate(hits) if h[1] >= t - 0.15 and team.get(h[0], team[me]) != team[me]), None)
    if theirs is None:
        return True  # they never got it
    _, at, swing = hits[theirs]
    after = hits[theirs + 1] if theirs + 1 < len(hits) else None
    if after and team.get(after[0]) == team[me] and after[1] - at < 2:
        return True  # your team had it straight back
    return k == "beaten" and swing is not None and swing < 3  # they got there first and did nothing with it


def fair(g):
    """Drop the mistakes that weren't: balls you or your team won anyway. Safe to run twice."""
    hits, team = g.get("hits") or [], {p["id"]: p["team"] for p in g["players"]}
    if g.get("live") or len(hits) < 2 or len(hits[0]) != 3:
        return g
    for p in g["players"]:
        for k in CONTEST:
            if (p.get("h") or {}).get(k):
                p["h"][k] = [t for t in p["h"][k] if not harmless(k, p["id"], t, hits, team)]
                if (p.get("hc") or {}).get(k):
                    p["hc"][k] = [t for t in p["hc"][k] if t in p["h"][k]]
    return g


def guest(account):
    """What someone is called on the site when nobody recognised them: a fingerprint, never the account ID itself."""
    return "guest:" + hashlib.sha256(account.encode()).hexdigest()[:12]


def unnamed(key):
    return f"Unnamed ({key.split(':', 1)[1][:4]})"


def codes(players):
    """{account ID shown as a name: that player's id}, for games read before the worker looked out for it."""
    return {p["name"]: p["id"] for p in players if p["id"].startswith("guest:") and p["id"] == guest(f"{p.get('platform')}:{p['name']}")}


def average(rows):
    if not rows:
        return None
    out = {}
    for k in rows[0]:
        vals = [r[k] for r in rows if r.get(k) is not None]
        out[k] = round(sum(vals) / len(vals), 2) if vals else None
    return out


def row(g, me):
    """One game's line in the library. `me` is the player whose habits and shots it holds."""
    mine = next((p for p in g["players"] if p["id"] == me), None)
    out = {k: g[k] for k in ("id", "title", "epoch", "playlist", "mode", "size", "map", "season",
                             "duration", "overtime", "forfeit", "score", "winner")}
    out["players"] = [{"id": p["id"], "name": p["name"], "team": p["team"],
                       "b": [p["s"][k] for k in ("score", "goals", "assists", "saves", "shots")]} for p in g["players"]]
    out["goals"] = [[e["team"], *e.get("clock", [0, 1])] for e in g["events"] if e["k"] == "goal"]
    out["live"] = bool(g.get("live"))
    if mine:
        out["team"] = mine["team"]
        out["mvp"] = bool(mine.get("mvp"))
        out["me"] = mine["s"]
        them = [p for p in g["players"] if p["team"] != mine["team"]]
        out["opp"] = average([p["s"] for p in them])
        if mine.get("h"):  # moments of each habit for you, and how often an opponent did the same
            out["h"], out["hc"] = mine["h"], mine.get("hc") or {}  # hc: the ones a goal against you followed
            out["oh"] = average([{k: None if v is None else len(v) for k, v in p["h"].items()} for p in them if p.get("h")])
            out["shots"] = [[int(s["p"] == me), int(s["team"] == mine["team"]), *s["from"], *s["to"], s["out"], s["xg"], s["rt"], s["speed"], s.get("hard"), s.get("hit", s["from"])]
                            for s in g.get("shots", [])]
            out["routes"] = g.get("routes", {}).get(me, {})
            out["cost"] = sorted([h[1:] for h in g.get("hits", []) if h[0] == me and h[2] is not None and h[2] <= -8], key=lambda h: h[1])[:4]
            out["best"] = sorted([h[1:] for h in g.get("hits", []) if h[0] == me and h[2] is not None and h[2] >= 8], key=lambda h: -h[1])[:3]
            side = mine["team"]
            out["kicks"] = [[k["rt"], int(k["takers"][side]["p"] == me), k["from"], None if k["won"] is None else int(k["won"] == side),
                             None if k["goal"] is None else int(k["goal"] == side), k["takers"][side]["how"], k["takers"][side]["sec"], int(k["takers"][side]["hit"]),
                             (k["takers"][1 - side] or {}).get("sec"), None if k["first"] is None else int(k["first"] == side),
                             [[-p[0], -p[1], *p[2:]] for p in k["path"]] if side else k["path"]]
                            for k in g.get("kicks", []) if k["takers"][side]]
            out["under"] = [g["under"][mine["team"]], g["under"][1 - mine["team"]]] if g.get("under") else None
            out["saved"] = round(sum(s["xg"] or 0 for s in g.get("shots", []) if s.get("by") == me), 2)
    return out


def lift(g, blob):
    """Kickoffs read before the ball's height was kept: look it up in the saved movement. Returns whether anything changed."""
    todo = [k for k in g.get("kicks") or [] if k["path"] and len(k["path"][0]) == 2]
    if not todo or not blob:
        return False
    raw = gzip.decompress(blob)
    size = struct.unpack_from("<I", raw)[0]
    head, data = json.loads(raw[4:4 + size]), raw[4 + size:]
    n, stride, t = head["n"], head["stride"], head["t"]

    def column(c):
        if not head.get("pack"):
            return [struct.unpack_from("<h", data, 2 * (i * stride + c))[0] for i in range(n)]
        out, v = [], 0  # packed by worker.py: one column at a time, as changes, all the low bytes first
        for i in range(c * n, (c + 1) * n):
            v = (v + data[i] + (data[n * stride + i] << 8) + 32768) % 65536 - 32768
            out.append(v)
        return out
    x, y, z = column(0), column(1), column(2)
    for k in todo:
        near = [i for i in range(n) if k["rt"] * 1000 <= t[i] <= k["rt"] * 1000 + 9000]
        start = min(near, key=lambda i: math.dist((x[i], y[i]), k["path"][0]), default=None)
        if start is None or math.dist((x[start], y[start]), k["path"][0]) > 200:
            continue
        i = start
        for j, p in enumerate(k["path"]):
            while i < n - 1 and t[i] - t[start] < 330 * j:
                i += 1
            p.append(z[i])
    return any(len(k["path"][0]) == 3 for k in todo)
