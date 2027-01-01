"""Finds repeated mistakes in one replay, each with the moment it happened, plus shots and boost routes.

A mistake only counts when there was something better to do: being out of boost is not one, driving past small pads
while out of boost is. Each one also records whether a goal against you followed within COST seconds.
Every rule is measured for all players, so your numbers can be compared with the people you play against.
"""
import math
from collections import Counter

import threat

B = 100 / 255
COST = 6  # seconds
KEYS = ("empty", "stopped", "giveaway", "double", "ahead", "bunched", "overfill", "beaten", "whiff", "demoed")


def _xyz(p):
    return (p["x"], p["y"], p["z"]) if isinstance(p, dict) else tuple(p)


def player_or(key, who):
    return key(who) if who else None


def chance(f):
    """Chance that a shot on target goes in."""
    M = threat.MODEL["xg"]
    z = M["b"] + sum(w * (v - m) / s for w, v, m, s in zip(M["w"], f, M["m"], M["s"]))
    return round(1 / (1 + math.exp(-z)), 3)


def study(events, data, live, t0, team_of, key):
    """events: the parser's event log. live: whether each frame is active play. key: turns a parser player into our id."""
    meta = data["frame_data"]["metadata_frames"]
    times = [m["time"] for m in meta]
    n = len(times)
    ball = [None] * n
    for i, f in enumerate(data["frame_data"]["ball_data"]["frames"][:n]):
        if isinstance(f, dict):
            ball[i] = _xyz(f["Data"]["rigid_body"]["location"])
    cars = {}
    for pid, v in data["frame_data"]["players"]:
        row = cars[key(pid)] = [None] * n
        for i, f in enumerate(v["frames"][:n]):
            if isinstance(f, dict):
                b = f["Data"]["rigid_body"]
                q = b["rotation"]
                row[i] = (*_xyz(b["location"]), *(_xyz(b["linear_velocity"]) if b.get("linear_velocity") else (0, 0, 0)), f["Data"].get("boost_amount") or 0,
                          1 - 2 * (q["y"] ** 2 + q["z"] ** 2), 2 * (q["x"] * q["y"] + q["w"] * q["z"]), 2 * (q["x"] * q["z"] - q["w"] * q["y"]))
    sign = {p: 1 if t == 0 else -1 for p, t in team_of.items()}  # own goal at negative depth
    mates = {p: [o for o in team_of if o != p and team_of[o] == team_of[p] and o in cars] for p in team_of}
    foes = {p: [o for o in team_of if team_of[o] != team_of[p] and o in cars] for p in team_of}
    size = max(Counter(team_of.values()).values(), default=1)
    found = {p: {k: [] for k in KEYS} for p in team_of}
    mark = lambda p, k, i: found[p][k].append(round(times[max(0, min(n - 1, i))] - t0, 1)) if p in found else None

    began, since = None, [0.0] * n  # seconds since play last restarted
    for i in range(n):
        if live[i]:
            began = times[i] if began is None else began
            since[i] = times[i] - began
        else:
            began = None

    # Small pads, and when each was there to take. A small pad comes back after 4 seconds.
    spots = {p["pad_id"]: (p["position"]["x"], p["position"]["y"]) for p in data["boost_pads"] if p["size"] == "Small"}
    taken = {k: [] for k in spots}
    for e in data["boost_pad_events"]:
        if isinstance(e["kind"], dict) and "PickedUp" in e["kind"] and e["pad_id"] in taken:
            taken[e["pad_id"]].append(e["time"])

    def passed(p, a, b):
        """Small pads a player drove by within reach, and left, between two frames. Going for the ball doesn't count."""
        left, row = [], cars[p]
        for pad, (x, y) in spots.items():
            close, when = 1e9, None
            for i in range(a, b, 2):
                c = row[i]
                if not c or c[2] > 120 or c[3] ** 2 + c[4] ** 2 < 360000 or ball[i] and math.dist(c[:3], ball[i]) < 1500:
                    continue
                d = math.hypot(c[0] - x, c[1] - y)
                if d < close:
                    close, when = d, i
            if when is not None and close < 600 and not any(-0.3 < times[when] - t < 4.1 for t in taken[pad]) and not any(0 <= t - times[when] < 0.6 for t in taken[pad]):
                left.append(when)
        return sorted(left)

    def cover(p, i, line):
        """Teammates between the ball and our goal."""
        return [m for m in mates[p] if cars[m][i] and cars[m][i][1] * sign[m] < line * sign[m]]

    facing = {}
    for p, row in cars.items():
        if p not in found:
            continue
        starts, seen, toward = {"empty": None, "stopped": None}, 0, 0
        for i in range(n):
            c = row[i] if live[i] else None
            for k, on, least in (("empty", c is not None and c[6] < 2, 1.5), ("stopped", c is not None and since[i] > 4 and c[3] ** 2 + c[4] ** 2 + c[5] ** 2 < 250000, 2.5)):
                if on and starts[k] is None:
                    starts[k] = i
                elif not on and starts[k] is not None:
                    if k == "empty" and times[i] - times[starts[k]] >= 1.5:
                        left = passed(p, starts[k], i)
                        if len(left) >= 2:  # one can be a fair choice, two in a row is a habit
                            mark(p, k, left[1])
                    elif k == "stopped" and times[i] - times[starts[k]] >= least:
                        j = starts[k]
                        # Waiting in your own net, or while the ball is far up the field, is fine.
                        if math.hypot(row[j][0], row[j][1] + 5120 * sign[p]) > 1500 and ball[j] and math.dist(row[j][:3], ball[j]) < 4500:
                            mark(p, k, j)
                    starts[k] = None
            if c and ball[i] and i % 4 == 0:
                d = (ball[i][0] - c[0], ball[i][1] - c[1], ball[i][2] - c[2])
                far = math.sqrt(d[0] ** 2 + d[1] ** 2 + d[2] ** 2) or 1
                seen += 1
                toward += (d[0] * c[7] + d[1] * c[8] + d[2] * c[9]) / far > 0.5
        facing[p] = round(100 * toward / seen, 1) if seen else None

    log = {}
    for e in events:
        log.setdefault(e["meta"]["stream"], []).append(e["payload"]["payload"])
    shots_raw = [e for e in data["player_stat_events"] if e["kind"] == "Shot" and e.get("shot")]
    goals = data["goal_events"]
    touches = sorted(({"i": min(e["frame"], n - 1), "p": key(e["player"]), "at": _xyz(e["ball_position"])} for e in log.get("touch", []) if e.get("player")), key=lambda e: e["i"])
    near = lambda p, i, at: math.dist(cars[p][i][:3], at) if cars[p][i] else 1e9

    last_double, last_touch = {}, {}
    for j, e in enumerate(touches):
        p, i = e["p"], e["i"]
        if p not in found:
            continue
        # Two teammates on one ball: you were right there and closing in when your teammate hit it.
        for m in mates[p]:
            c = cars[m][i]
            if since[i] < 5 or not c or near(m, i, e["at"]) > 500 or times[i] - last_touch.get(m, -9) < 1.5 or times[i] - last_double.get(m, -9) < 3:
                continue
            d = [e["at"][a] - c[a] for a in range(3)]
            if sum(d[a] * c[3 + a] for a in range(3)) / (math.hypot(*d) or 1) > 500 and not [o for o in cover(m, i, e["at"][1]) if o != p]:  # and nobody stayed back
                mark(m, "double", i)
                last_double[m] = times[i]
        last_touch[p] = times[i]
        nxt = touches[j + 1] if j + 1 < len(touches) else None
        if nxt and nxt["p"] in foes[p] and 0.2 < times[nxt["i"]] - times[i] < 3 and since[i] > 5 and all(live[i:nxt["i"]]):
            alone = min((near(o, i, e["at"]) for o in foes[p]), default=0) > 1200
            shot = any(key(s["player"]) == p and abs(s["time"] - times[i]) < 1 for s in shots_raw)
            if alone and not shot and e["at"][1] * sign[p] < 0:  # in your own half, where it hurts
                mark(p, "giveaway", i)

    for e in log.get("beaten_to_ball", []):
        p, i = key(e["player"]), min(e["frame"], n - 1)
        if p in found and ball[i] and since[i] > 5 and not cover(p, i, ball[i][1]):  # with a teammate behind you, it was worth a try
            mark(p, "beaten", i)
    for e in log.get("whiff", []):
        p, i = key(e["player"]), min(e["frame"], n - 1)
        if e.get("kind") == "whiff" and p in found:
            nxt = next((t for t in touches if t["i"] > i), None)
            if nxt and nxt["p"] in foes[p] and times[nxt["i"]] - times[i] < 3:
                mark(p, "whiff", i)
    for e in data["demolish_infos"]:
        a, p, i = player_or(key, e["attacker"]), player_or(key, e["victim"]), min(e["frame"], n - 1)
        j = next((k for k in range(i, -1, -1) if times[i] - times[k] >= 0.8), 0)
        if p in cars and a in cars and a in foes.get(p, ()) and cars[p][j] and cars[a][j]:
            me, d = cars[p][j], [cars[a][j][k] - cars[p][j][k] for k in range(3)]
            if sum(d[k] * me[7 + k] for k in range(3)) / (math.hypot(*d) or 1) > 0.3:  # they came from in front of you
                mark(p, "demoed", i)
    for e in log.get("boost_pickups", []):
        p, i = key(e["player_id"]), min(e["frame"], n - 1)
        if p in found and p in cars and cars[p][i] and e.get("pad_type") == "big" and e.get("activity") == "active" and (e.get("overfill_amount") or 0) * B >= 50:
            if cars[p][i][1] * sign[p] < 0 and any(cars[m][i] and cars[m][i][6] * B < 30 for m in mates[p]):  # taking theirs is fine
                mark(p, "overfill", i)

    shots = []
    for s in shots_raw:
        p, i, v = key(s["player"]), min(s["frame"], n - 1), s["shot"]
        if p not in found:
            continue
        way, at = sign[p], _xyz(v["ball_position"])
        later = [x["time"] for x in shots_raw if key(x["player"]) == p and x["time"] > s["time"]]
        goal = next((g for g in goals if g["player"] and key(g["player"]) == p and 0 <= g["time"] - s["time"] < 6 and not any(t < g["time"] for t in later)), None)
        gy = 5120 * way
        j = next((k for k in range(i + 1, min(i + 12, n)) if ball[k] and ball[i] and times[k] - times[i] > 0.09), None)
        moved = [(ball[j][a] - ball[i][a]) / (times[j] - times[i]) for a in range(3)] if j else [0, 0, 0]  # some replays leave out the ball's speed
        speed = v.get("ball_speed") if v.get("ball_speed") is not None else math.hypot(*moved)
        line = (0 - at[0], gy - at[1])
        reach = math.hypot(*line) or 1
        lane, best = 0, 4000.0
        for o in foes[p]:
            c = cars[o][i]
            if c:
                along = ((c[0] - at[0]) * line[0] + (c[1] - at[1]) * line[1]) / reach
                off = abs((c[0] - at[0]) * line[1] - (c[1] - at[1]) * line[0]) / reach
                if 0 < along < reach + 900:
                    lane += off < 1000
                    best = min(best, off)
                if c[1] * way < at[1] * way and math.dist(c[:3], at) < 800:
                    best = min(best, 2000)
        wide = abs(math.atan2(893 - at[0], abs(line[1]) + 1) - math.atan2(-893 - at[0], abs(line[1]) + 1))
        inside = bool((v.get("projected_goal_line_crossing") or {}).get("inside_goal_mouth"))
        f = [min(reach, 9000), wide, v["ball_speed_toward_goal"] if v.get("ball_speed_toward_goal") is not None else (moved[0] * line[0] + moved[1] * line[1]) / reach, at[2], lane, best, float(inside)]
        saver = next((key(x["player"]) for x in data["player_stat_events"] if x["kind"] == "Save" and key(x["player"]) in foes[p] and 0 <= x["time"] - s["time"] < 4), None)
        harder = chance([*f[:2], 2600, *f[3:]]) if f[2] < 1900 and not goal else None  # the same shot at about 95 km/h
        # Where the ball got to: the goal, or the next touch.
        end = min(goal["frame"], n - 1) if goal else next((t["i"] for t in touches if t["i"] > i + 2), min(i + 45, n - 1))
        if times[end] - times[i] > 3 and not goal:
            end = next((k for k in range(i, n) if times[k] - times[i] > 1.5), n - 1)
        to = ball[end] or ball[max(0, end - 3)] or at
        result = "saved" if saver else "missed"
        foe = [o for o in shots if o["p"] == p and abs(o["rt"] - (s["time"] - t0)) < .05]
        if foe:
            continue
        # The game only calls it a shot once the ball is near the goal. Where it was hit is the shooter's last touch before that.
        hit = next((t["at"] for t in reversed(touches) if t["p"] == p and t["i"] <= i + 1 and times[i] - times[t["i"]] < 6), None) or at
        shots.append({"p": p, "hit": [round(x) for x in hit], "team": team_of[p], "rt": round(s["time"] - t0, 1), "from": [round(x) for x in at], "to": [round(x) for x in to], "out": "goal" if goal else result, "speed": round(speed), "f": [round(x, 3) for x in f], "xg": chance(f), "by": None if goal else saver, "hard": harder})
    # The game credits its scoreboard "ahead" on every shot against you, whether or not it went in.
    for s in shots:
        i = next((k for k in range(n) if times[k] - t0 >= s["rt"]), n - 1)
        for p in foes[s["p"]]:
            c = cars[p][i]
            # Being up the field is fine when the others cover it.
            if c and p in found and c[1] * sign[p] > s["from"][1] * sign[p] + 500 and len(cover(p, i, s["from"][1])) < max(1, size - 1):
                mark(p, "ahead", i)

    # Two defenders side by side while they attack: the one further from the ball could have dropped back.
    for t in (0, 1):
        way, held, done = 1 if t == 0 else -1, None, -9
        side, turn = [p for p in cars if team_of.get(p) == t], 0
        for i in range(0, n, 3):
            while turn < len(touches) and touches[turn]["i"] <= i:
                turn += 1
            pair = None
            if live[i] and ball[i] and ball[i][1] * way < -500 and turn and team_of.get(touches[turn - 1]["p"]) == 1 - t:
                back = sorted((math.dist(cars[p][i][:3], ball[i]), p) for p in side if cars[p][i] and cars[p][i][1] * way < ball[i][1] * way)
                if len(back) == 2:
                    a, b = cars[back[0][1]][i], cars[back[1][1]][i]
                    if math.dist(a[:2], b[:2]) < 900 and abs(b[1]) < 4300:
                        pair = back[1][1]
            if pair is None:
                held = None
            elif held is None or held[1] != pair:
                held = i, pair
            elif times[i] - times[held[0]] >= 0.6 and times[i] - done > 5:
                mark(pair, "bunched", i)
                done = times[i]

    # The chance of a goal for each side, twice a second, and how much each touch changed it.
    def moment(i, learn=False):
        j = max(0, i - 3)
        if not ball[i] or not ball[j] or not 0 < times[i] - times[j] < 0.6:
            return None
        vel = tuple((ball[i][a] - ball[j][a]) / (times[i] - times[j]) for a in range(3))
        now = {p: row[i][:7] for p, row in cars.items() if p in team_of and row[i]}
        if learn:
            row = [*ball[i], *vel, 0.0, 0.0] + [math.nan] * 56
            row[6:8] = [float(any(0 <= g["time"] - times[i] <= threat.AHEAD and (0 if g["scoring_team_is_team_0"] else 1) == t for g in goals)) for t in (0, 1)]
            slot = [8, 36]
            for p, c in now.items():
                at = slot[team_of[p]]
                if at < 36 + 28 * team_of[p]:
                    row[at:at + 7] = c
                    slot[team_of[p]] += 7
            lessons.append(row)
        return [threat.chance(threat.view(ball[i], vel, now, team_of, t)) for t in (0, 1)]

    lessons = []  # what learn.py trains on
    odds, last, under = {"t": [], "a": [], "b": []}, -1, [0.0, 0.0]
    for i in range(n):
        if live[i] and times[i] - last >= 0.5:
            m = moment(i, True)
            if m:
                gap = min(times[i] - last, 1) if last > 0 else 0.5
                last = times[i]
                odds["t"].append(round((times[i] - t0) * 1000))
                odds["a"].append(round(100 * m[0]))
                odds["b"].append(round(100 * m[1]))
                for t in (0, 1):
                    under[t] += gap * (m[1 - t] >= 0.2)
    felt = []
    for j, e in enumerate(touches):
        i, p = e["i"], e["p"]
        if p not in team_of:
            continue
        end = next((k for k in range(i, n) if times[k] - times[i] >= 0.35), n - 1)
        if j + 1 < len(touches):
            end = max(i + 3, min(end, touches[j + 1]["i"] - 1))
        end = min(end, n - 1)
        was, now = moment(max(0, i - 1)), moment(end)
        change = None
        if was and now and live[i] and live[end]:
            t = team_of[p]
            change = round(100 * ((now[t] - now[1 - t]) - (was[t] - was[1 - t])))
        felt.append([p, round(times[i] - t0, 1), change])

    kicks = []
    for e in log.get("kickoff", []):
        side = []
        for who in ("team_zero_taker", "team_one_taker"):
            k = e.get(who)
            side.append({"p": key(k["player"]), "hit": k.get("outcome") == "touched", "how": k.get("approach"), "sec": round(k["time_to_ball"], 2) if k.get("time_to_ball") else None,
                         "boost": round(k["boost_after"] * B) if k.get("boost_after") is not None else None} if k and k.get("player") else None)
        won = e.get("winning_team_is_team_0")
        scored = e.get("scoring_team_is_team_0") if e.get("kickoff_goal") and (e.get("time_to_goal") or 99) <= 10 else None
        # Who hit it first (None when both did at once), and where the ball went over the next four seconds.
        a, b = e.get("team_zero_taker_touch_time"), e.get("team_one_taker_touch_time")
        first = None if e.get("first_touch_team_is_team_0") is None or a is not None and b is not None and abs(a - b) < 0.05 else 0 if e["first_touch_team_is_team_0"] else 1
        path, i = [], e.get("first_touch_frame")
        if i is not None:
            start, due = times[min(i, n - 1)], 0.0
            for k in range(min(i, n - 1), n):
                if times[k] - start > 4.05 or not live[k] or not ball[k]:
                    break
                if times[k] - start >= due:
                    path.append([round(v) for v in ball[k][:3]])
                    due += 0.33
        kicks.append({"first": first, "path": path, "rt": round(e["movement_start_time"] - t0, 1) if e.get("movement_start_time") else round(e["start_time"] - t0, 1), "from": e.get("kickoff_type"), "takers": side,
                      "won": None if won is None else 0 if won else 1, "goal": None if scored is None else 0 if scored else 1})

    pads = {p["pad_id"]: f'{round(p["position"]["x"])},{round(p["position"]["y"])},{int(p["size"] == "Big")}' for p in data["boost_pads"]}
    routes, prev = {}, {}
    for e in data["boost_pad_events"]:
        if isinstance(e["kind"], dict) and "PickedUp" in e["kind"] and e["player"] and e["pad_id"] in pads:
            p = key(e["player"])
            was = prev.get(p)
            if was and was[1] != pads[e["pad_id"]] and 0 < e["time"] - was[0] < 6 and all(live[was[2]:e["frame"]]):
                routes.setdefault(p, Counter())[f'{was[1]}>{pads[e["pad_id"]]}'] += 1
            prev[p] = (e["time"], pads[e["pad_id"]], min(e["frame"], n - 1))
    for p in found:
        for k in KEYS:
            found[p][k].sort()
        if size < 2:
            found[p]["double"] = found[p]["overfill"] = found[p]["bunched"] = None  # needs a teammate
    against = {t: [g["time"] - t0 for g in goals if g["scoring_team_is_team_0"] == (t == 1)] for t in (0, 1)}
    cost = {p: {k: [t for t in v if any(0 <= g - t <= COST for g in against[team_of[p]])] for k, v in found[p].items() if v} for p in found}
    return {"lessons": {"rows": lessons, "shots": [[*s["f"], float(s["out"] == "goal")] for s in shots]}, "cost": {p: {k: v for k, v in c.items() if v} for p, c in cost.items()}, "found": found, "facing": facing, "shots": shots, "routes": {p: dict(r) for p, r in routes.items()}, "threat": odds, "touches": felt, "kicks": kicks, "under": [round(u, 1) for u in under]}
