"""Turn one .replay file into a stats summary plus compact playback frames."""
import array
import bisect
import gzip
import json
import os
import struct
from collections import Counter
from pathlib import Path

import subtr_actor

import habits
import library
from names import PLAYLISTS, map_name

SCHEMA = 13
B = 100 / 255  # the game stores boost as 0-255

# Every car body's number, name and hitbox. From https://github.com/ShinyEmii/Toga-Files (hitbox.csv).
CARS = {int(k): v for k, v in json.loads(Path(__file__).with_name("cars.json").read_text(encoding="utf-8")).items()}


# Counters the game itself writes. Rocket League added them in its September 2026 update.
OFFICIAL = {"MatchEpicSaves": "o_epic_saves", "MatchClears": "o_clears", "MatchCenters": "o_centers",
            "MatchAerialHits": "o_aerial_hits", "MatchFirstTouches": "o_first_touches",
            "MatchCrossbarHits": "o_crossbar_hits", "MatchBicycleHits": "o_bicycle_hits",
            "MatchJuggleHits": "o_juggle_hits", "MatchFlipResets": "o_flip_resets",
            "MatchPoolShots": "o_pool_shots", "MatchHighFives": "o_high_fives", "MatchLowFives": "o_low_fives"}


def official_counters(path):
    """Per player: the game's own counters, steering sensitivity and party leader."""
    with open(path, "rb") as f:
        raw = subtr_actor.parse_replay(f.read())
    wanted = set(OFFICIAL) | {"SteeringSensitivity", "PartyLeader"}
    fields = {i: o.split(":")[-1] for i, o in enumerate(raw["objects"])
              if o.startswith("TAGame.PRI_TA:") and o.split(":")[-1] in wanted
              or o == "Engine.PlayerReplicationInfo:UniqueId"}
    tracked = set(fields.values())
    owner, pending, out = {}, {}, {}
    for frame in raw["network_frames"]["frames"]:
        for gone in frame.get("deleted_actors", []):
            owner.pop(gone, None)
            pending.pop(gone, None)
        for u in frame["updated_actors"]:
            name = fields.get(u["object_id"])
            if not name:
                continue
            actor, value = u["actor_id"], next(iter(u["attribute"].values()))
            if name == "UniqueId":
                owner[actor] = player_key(value["remote_id"])
                out.setdefault(owner[actor], {}).update(pending.pop(actor, {}))
                continue
            if name == "PartyLeader":
                value = player_key(value["remote_id"]) if value else None
            target = out.setdefault(owner[actor], {}) if actor in owner else pending.setdefault(actor, {})
            target[name] = value
    return tracked, out


def player_key(remote_id, name=""):
    """Stable text id for a player, e.g. 'steam:7656...'."""
    if not remote_id:
        return None
    platform, value = next(iter(remote_id.items()))
    if isinstance(value, dict):
        value = value.get("online_id") or value.get("name") or name
    if not value:
        return None
    if platform == "SplitScreen":  # bots and couch players have no account
        value = f"{value}"
        platform = "local"
    return f"{platform.lower()}:{value}"


def _labels(entry):
    return {l["key"]: l["value"] for l in entry["labels"]}


def _ratio(a, b):
    return a / b if b else 0.0


def player_stats(mods, key):
    """Flatten the parser's per-player modules into the numbers the UI shows."""
    def mod(name):
        for row in (mods.get(name) or {}).get("player_stats") or []:
            if player_key(row["player_id"]) == key:
                return row["stats"]
        return {}

    core, boost, move, pos = mod("core"), mod("boost"), mod("movement"), mod("positioning")
    touch, demo, bump, slide = mod("touch"), mod("demo"), mod("bump"), mod("powerslide")
    kick, fifty, whiff, rot = mod("kickoff"), mod("fifty_fifty"), mod("whiff"), mod("rotation")
    carry, dribble = mod("ball_carry"), mod("air_dribble")
    g = lambda d, k: d.get(k) or 0
    actions = Counter()
    for e in (touch.get("labeled_action_counts") or {}).get("entries", []):
        actions[_labels(e).get("action")] += e["count"]

    bt, mt, pt = g(boost, "tracked_time"), g(move, "tracked_time"), g(pos, "tracked_time")
    pct = lambda d, k, total: 100 * _ratio(g(d, k), total)
    mins = bt / 60
    s = {
        # core
        "score": g(core, "score"), "goals": g(core, "goals"), "assists": g(core, "assists"),
        "saves": g(core, "saves"), "shots": g(core, "shots"),
        "shooting_pct": 100 * _ratio(g(core, "goals"), g(core, "shots")),
        "demos": g(demo, "demos_inflicted"), "deaths": g(demo, "demos_taken"),
        "last_back_conceded": g(core, "goals_conceded_while_last_defender"),
        # mechanics
        "touches": g(touch, "touch_count") or sum(actions.values()),
        "aerial_touches": g(touch, "aerial_touch_count"), "high_aerials": g(touch, "high_aerial_touch_count"),
        "hard_hits": g(touch, "hard_hit_count"), "first_touches": g(touch, "first_touch_count"),
        "clears": actions["clear"], "centers": g(mod("center"), "count"),
        "passes": g(mod("pass"), "completed_pass_count"), "whiffs": g(whiff, "whiff_count"),
        "beaten": g(whiff, "beaten_to_ball_count"),
        "flip_resets": g(mod("flip_reset"), "count"), "wavedashes": g(mod("wavedash"), "count"),
        "speed_flips": g(mod("speed_flip"), "count"), "half_flips": g(mod("half_flip"), "count"),
        "flicks": g(mod("flick"), "count"), "carries": g(carry, "carry_count"),
        "carry_time": g(carry, "total_carry_time"), "air_dribbles": g(dribble, "count"),
        "double_taps": g(mod("double_tap"), "count"), "one_timers": g(mod("one_timer"), "count"),
        "ceiling_shots": g(mod("ceiling_shot"), "count"),
        "fifties": g(fifty, "count"), "fifty_wins": g(fifty, "wins"),
        "fifty_losses": g(fifty, "losses"),
        "kickoff_touches": g(kick, "touches"), "kickoff_misses": g(kick, "misses"),
        "bumps": g(bump, "bumps_inflicted"), "bumped": g(bump, "bumps_taken"),
        "powerslides": g(slide, "press_count"), "powerslide_time": g(slide, "total_duration"),
        # boost
        "avg_boost": B * _ratio(g(boost, "boost_integral"), bt),
        "bpm": B * _ratio(g(boost, "amount_used"), mins),
        "bcpm": B * _ratio(g(boost, "amount_collected"), mins),
        "boost_collected": B * g(boost, "amount_collected"), "boost_used": B * g(boost, "amount_used"),
        "boost_stolen": B * g(boost, "amount_stolen"),
        "boost_big": B * g(boost, "amount_collected_big"), "boost_small": B * g(boost, "amount_collected_small"),
        "big_pads": g(boost, "big_pads_collected"), "small_pads": g(boost, "small_pads_collected"),
        "big_stolen": g(boost, "big_pads_stolen"), "small_stolen": g(boost, "small_pads_stolen"),
        "overfill": B * g(boost, "overfill_total"), "overfill_stolen": B * g(boost, "overfill_from_stolen"),
        "boost_supersonic": B * g(boost, "amount_used_while_supersonic"),
        "pct_zero_boost": pct(boost, "time_zero_boost", bt), "pct_full_boost": pct(boost, "time_hundred_boost", bt),
        "pct_b0_25": pct(boost, "time_boost_0_25", bt), "pct_b25_50": pct(boost, "time_boost_25_50", bt),
        "pct_b50_75": pct(boost, "time_boost_50_75", bt), "pct_b75_100": pct(boost, "time_boost_75_100", bt),
        # movement (speed in unreal units/s; distance in uu)
        "avg_speed": _ratio(g(move, "speed_integral"), mt), "distance": g(move, "total_distance"),
        "pct_slow": pct(move, "time_slow_speed", mt), "pct_boost_speed": pct(move, "time_boost_speed", mt),
        "pct_supersonic": pct(move, "time_supersonic_speed", mt), "pct_ground": pct(move, "time_on_ground", mt),
        "pct_low_air": pct(move, "time_low_air", mt), "pct_high_air": pct(move, "time_high_air", mt),
        # positioning
        "pct_def_third": pct(pos, "time_defensive_third", pt), "pct_neu_third": pct(pos, "time_neutral_third", pt),
        "pct_off_third": pct(pos, "time_offensive_third", pt), "pct_def_half": pct(pos, "time_defensive_half", pt),
        "pct_off_half": pct(pos, "time_offensive_half", pt), "pct_behind_ball": pct(pos, "time_behind_ball", pt),
        "pct_ahead_ball": pct(pos, "time_in_front_of_ball", pt),
        "pct_closest": pct(pos, "time_closest_to_ball_team", pt), "pct_farthest": pct(pos, "time_farthest_from_ball", pt),
        "pct_most_back": pct(pos, "time_most_back", pt), "pct_most_forward": pct(pos, "time_most_forward", pt),
        "dist_ball": _ratio(g(pos, "sum_distance_to_ball"), pt),
        "dist_ball_poss": _ratio(g(pos, "sum_distance_to_ball_has_possession"), g(pos, "time_has_possession")),
        "dist_ball_noposs": _ratio(g(pos, "sum_distance_to_ball_no_possession"), g(pos, "time_no_possession")),
        "dist_mates": _ratio(g(pos, "sum_distance_to_teammates"), pt),
        "pct_first_man": pct(rot, "time_first_man", g(rot, "active_game_time")),
        "longest_first_man": g(rot, "longest_first_man_stint_time"),
        "time": bt,
    }
    return {k: round(v, 3) if isinstance(v, float) else v for k, v in s.items()}


def _time_split(mods, module, key):
    out = Counter()
    stats = (mods.get(module) or {}).get("stats") or {}
    for e in (stats.get("labeled_time") or {}).get("entries", []):
        out[_labels(e).get(key)] += e["value"]
    return dict(out)


def psychos(events, hits, header, rows, team_of):
    """Tags goals hit out of the air off your own backboard and the length of the field, and returns how many each player scored.
    rows: what _frames packed. The ball has to come off the wall at least 500 up, and be hit at least 250 up within 3.5 seconds, in your own third."""
    times, stride, count = header["t"], header["stride"], Counter()
    for e in events:
        if e["k"] != "goal" or not e["p"]:
            continue
        e["tags"] = [t for t in e.get("tags", []) if t != "psycho"]
        way = 1 if e["team"] == 0 else -1

        def ball(sec):
            i = min(bisect.bisect_left(times, sec * 1000), len(times) - 1)
            return rows[i * stride + 1] * way, rows[i * stride + 2], rows[i * stride]
        before = [h for h in hits if h[1] <= e["rt"] + 0.1]
        # A defender getting a touch on it right at the goal doesn't undo the shot.
        while before and before[-1][0] != e["p"] and team_of.get(before[-1][0]) != e["team"] and ball(before[-1][1])[0] > 3500:
            before.pop()
        if not before or before[-1][0] != e["p"]:
            continue
        shot = before[-1][1]
        y, z, x = ball(shot)
        if x == -32768 or y > -1700 or z < 250:
            continue
        first, last = bisect.bisect_left(times, (shot - 3.5) * 1000), bisect.bisect_left(times, shot * 1000)
        wall = [i for i in range(first, min(last, len(times))) if rows[i * stride] != -32768 and rows[i * stride + 1] * way < -4880 and rows[i * stride + 2] > 500]
        if wall and not any(times[wall[-1]] / 1000 + 0.1 < t < shot - 0.05 and who != e["p"] for who, t, *_ in before):
            e["tags"].append("psycho")
            count[e["p"]] += 1
    return count


def once(events):
    """A replay can report one pickup twice, seconds apart and with the same number. Only the first was real."""
    seen, out = set(), []
    for e in events:
        if isinstance(e["kind"], dict) and "PickedUp" in e["kind"]:
            one = e["pad_id"], e["kind"]["PickedUp"]["sequence"]
            if one in seen:
                continue
            seen.add(one)
        out.append(e)
    return out


def _frames(data, order):
    """Pack ball + car motion as int16 rows; JSON header holds clocks."""
    meta = data["frame_data"]["metadata_frames"]
    ball = data["frame_data"]["ball_data"]["frames"]
    cars = {player_key(pid): v["frames"] for pid, v in data["frame_data"]["players"]}
    # Active play is by far the most common game state in every replay.
    live_state = Counter(m["replicated_game_state_name"] for m in meta).most_common(1)[0][0]

    t0 = meta[0]["time"]
    clock, play = 0.0, []       # seconds of live play elapsed at each frame
    ot_frame, prev = None, None
    for i, m in enumerate(meta):
        if prev is not None:
            if m["replicated_game_state_name"] == live_state:
                clock += min(max(m["time"] - prev["time"], 0), 0.5)
            if ot_frame is None and prev["seconds_remaining"] == 0 and m["seconds_remaining"] > 0:
                ot_frame = i
        play.append(clock)
        prev = m

    pad_no = {p["pad_id"]: i for i, p in enumerate(data["boost_pads"])}
    taken = [[pad_no[e["pad_id"]], round((e["time"] - t0) * 1000)] for e in data["boost_pad_events"]
             if isinstance(e["kind"], dict) and "PickedUp" in e["kind"] and e["pad_id"] in pad_no]
    ts, sr, live, pl = [], [], [], []
    rows = array.array("h")
    clip = lambda v: max(-32767, min(32767, int(round(v))))
    last = -1.0
    for i, m in enumerate(meta):
        t = m["time"] - t0
        if t - last < 0.03 and i != len(meta) - 1:  # every position the game saved, about 22 a second
            continue
        last = t
        ts.append(round(t * 1000))
        pl.append(round(play[i] * 1000))
        sr.append(m["seconds_remaining"])
        live.append(int(m["replicated_game_state_name"] == live_state))
        f = ball[i]
        if isinstance(f, dict):
            l = f["Data"]["rigid_body"]["location"]
            rows.extend((clip(l["x"]), clip(l["y"]), clip(l["z"])))
        else:
            rows.extend((-32768, 0, 0))
        for key in order:
            fr = cars.get(key)
            f = fr[i] if fr and i < len(fr) else None
            if not isinstance(f, dict):
                rows.extend((-32768, 0, 0, 0, 0, 0, 0, 0))
                continue
            d = f["Data"]
            l, q = d["rigid_body"]["location"], d["rigid_body"]["rotation"]
            boost = max(0, min(255, int(d.get("boost_amount") or 0)))
            rows.extend((clip(l["x"]), clip(l["y"]), clip(l["z"]),
                         clip(q["x"] * 32767), clip(q["y"] * 32767), clip(q["z"] * 32767), clip(q["w"] * 32767),
                         boost + (256 if d.get("boost_active") else 0)))
        q = f_ball["Data"]["rigid_body"]["rotation"] if isinstance(f_ball := ball[i], dict) else {}
        rows.extend(clip((q.get(k) or 0) * 32767) for k in "xyzw")
    # When each player switched ball cam on (1) or off (0).
    cams = {}
    for pid, events in data.get("player_camera_events") or []:
        out = cams.setdefault(player_key(pid), [])
        for e in events:
            on = e["ball_cam_active"]
            if on is not None and e["frame"] < len(meta) and (not out or out[-1][1] != int(on)):
                out.append([round((meta[e["frame"]]["time"] - t0) * 1000), int(on)])
    header = {"n": len(ts), "cams": cams, "stride": 7 + 8 * len(order), "spin": 3 + 8 * len(order), "players": order, "t": ts, "play": pl, "sr": sr, "live": live,
              "ot": None if ot_frame is None else round((meta[ot_frame]["time"] - t0) * 1000),
              "taken": taken, "pads": [[round(p["position"]["x"]), round(p["position"]["y"]), int(p["size"] == "Big")] for p in data["boost_pads"]]}
    return header, rows, t0, play


def parse(path, lessons=None):
    """Returns (summary dict, gzipped frame blob)."""
    path = str(path)
    # The order matters on a small server: each of these needs a lot of memory for a moment, and the last one's result stays big.
    tracked, extra = official_counters(path)
    summed = subtr_actor.get_summed_stats(path)
    try:
        log, no_log = subtr_actor.get_stats_events(path)["events"], None
    except Exception as e:  # handled below, where it's used
        log, no_log = None, e
    data = subtr_actor.get_replay_frames_data(path)
    data["boost_pad_events"] = once(data["boost_pad_events"])
    meta, mods = summed["replay_meta"], summed["modules"]
    head = dict(meta["all_headers"])
    game = meta["game_type"]

    players = []
    for team, side in enumerate(("team_zero", "team_one")):
        for p in meta[side]:
            key = player_key(p["remote_id"], p["name"])
            body = CARS.get(p.get("car_body_id")) or [None, None]
            players.append({
                "id": key, "name": p["name"], "team": team, "platform": key.split(":")[0],
                "car": body[0], "hitbox": p.get("car_hitbox_family") or body[1],
                "camera": p.get("camera_settings"), "s": player_stats(mods, key)})
    parties = Counter(e.get("PartyLeader") for e in extra.values())
    for p in players:
        mine = extra.get(p["id"], {})
        for field, name in OFFICIAL.items():
            # None means this version of the game did not record it; 0 means it never happened.
            p["s"][name] = mine.get(field, 0) if field in tracked else None
        steer = mine.get("SteeringSensitivity")
        p["steering"] = round(steer, 2) if steer else None
        leader = mine.get("PartyLeader")
        p["party"] = leader if leader and parties[leader] > 1 else None
    names = {p["id"]: p for p in players}
    order = [p["id"] for p in players]
    header, rows, t0, play = _frames(data, order)

    def at(e):
        i = min(e["frame"], len(play) - 1)
        return {"t": round(play[i], 2), "rt": round(e["time"] - t0, 2)}

    def goal_clock(frame, rt):
        """[seconds on the match clock, 1 in overtime (counts up)]"""
        frames = data["frame_data"]["metadata_frames"]
        extra = header["ot"] is not None and rt * 1000 >= header["ot"]
        return [frames[min(frame, len(frames) - 1)]["seconds_remaining"], int(extra)]

    state = Counter(m["replicated_game_state_name"] for m in data["frame_data"]["metadata_frames"]).most_common(1)[0][0]
    try:
        if no_log:
            raise no_log
        seen = habits.study(log, data, [m["replicated_game_state_name"] == state for m in data["frame_data"]["metadata_frames"]],
                            t0, {p["id"]: p["team"] for p in players}, player_key)
    except Exception as e:  # coaching extras must never cost the replay itself
        print(f"No coaching data for {os.path.basename(path)}: {type(e).__name__}: {e}")
        seen = {"cost": {}, "found": {}, "facing": {}, "shots": [], "routes": {}, "threat": None, "touches": [], "kicks": [], "under": None}
    if lessons is not None and seen.get("lessons"):  # numbers for learn.py, kept out of the replay's own data
        lessons.update(seen["lessons"])
    header["threat"] = seen["threat"]
    for p in players:
        p["h"] = seen["found"].get(p["id"])
        p["hc"] = seen["cost"].get(p["id"])
        p["s"]["pct_facing_ball"] = seen["facing"].get(p["id"])
    for s in seen["shots"]:
        s.pop("f")

    tags = {}
    for name, m in mods.items():
        if name.endswith("_goal"):
            for e in m.get("events") or []:
                tags.setdefault(e["goal_index"], []).append(name[:-5].replace("_", " "))
    context = (mods.get("core") or {}).get("goal_context") or []
    speeds = {c["frame"]: c.get("ball_speed_at_goal") for c in context}

    events = []
    for i, e in enumerate(data["goal_events"]):
        events.append({"k": "goal", **at(e), "team": 0 if e["scoring_team_is_team_0"] else 1,
                       "p": player_key(e["player"]) if e["player"] else None,
                       "clock": goal_clock(e["frame"], e["time"] - t0),
                       "score": [e["team_zero_score"], e["team_one_score"]],
                       "speed": round(speeds.get(e["frame"]) or 0), "tags": tags.get(i, [])})
    for e in data["player_stat_events"]:
        kind = str(e["kind"]).lower()
        if kind in ("shot", "save", "assist"):
            events.append({"k": kind, **at(e), "team": 0 if e["is_team_0"] else 1, "p": player_key(e["player"])})
    demo_half = {k: [0, 0, 0, 0] for k in order}  # inflicted def/off, taken def/off
    for e in data["demolish_infos"]:
        a, v = player_key(e["attacker"]), player_key(e["victim"])
        where = e["victim_location"]
        events.append({"k": "demo", **at(e), "team": names[a]["team"] if a in names else None, "p": a, "v": v,
                       "x": round(where["x"]), "y": round(where["y"])})
        for who, base in ((a, 0), (v, 2)):
            if who in names:
                own_half = (where["y"] < 0) == (names[who]["team"] == 0)
                demo_half[who][base + (0 if own_half else 1)] += 1
    for p in players:
        d = demo_half[p["id"]]
        p["s"].update(demos_def=d[0], demos_off=d[1], deaths_def=d[2], deaths_off=d[3])
    events.sort(key=lambda e: e["rt"])

    # Pad positions (not car positions) so pickups stack on the pad in the map.
    pads = {p["pad_id"]: p for p in data["boost_pads"]}
    pickups = {}
    for e in data["boost_pad_events"]:
        if isinstance(e["kind"], dict) and "PickedUp" in e["kind"] and e["player"]:
            pad = pads.get(e["pad_id"])
            if pad:
                k = player_key(e["player"])
                spot = f'{round(pad["position"]["x"])},{round(pad["position"]["y"])},{int(pad["size"] == "Big")}'
                pickups.setdefault(k, Counter())[spot] += 1
    for p in players:  # the table and the map count the same pickups
        got = [(float(spot.split(",")[1]), spot.endswith(",1"), n) for spot, n in pickups.get(p["id"], {}).items()]
        if got:
            theirs = lambda y: y > 0 if p["team"] == 0 else y < 0
            p["s"].update(big_pads=sum(n for _, big, n in got if big), small_pads=sum(n for _, big, n in got if not big),
                          big_stolen=sum(n for y, big, n in got if big and theirs(y)), small_stolen=sum(n for y, big, n in got if not big and theirs(y)))

    score = [head.get("Team0Score") or 0, head.get("Team1Score") or 0]
    winner = head.get("WinningTeam")
    if winner not in (0, 1):
        winner = None if score[0] == score[1] else int(score[1] > score[0])
    if winner is not None:
        side = [p for p in players if p["team"] == winner]
        if side:
            max(side, key=lambda p: p["s"]["score"])["mvp"] = True

    pid, mode = game.get("playlist_id"), game.get("game_mode")
    playlist = PLAYLISTS.get(pid) or f"{game.get('game_type')} {mode}"
    size = max(sum(p["team"] == 0 for p in players), sum(p["team"] == 1 for p in players))
    summary = {
        "guid": head.get("MatchGUID"), "file": os.path.basename(path),
        "id": head.get("Id") or os.path.splitext(os.path.basename(path))[0],
        "title": head.get("ReplayName") or "", "epoch": int(head.get("MatchStartEpoch") or os.path.getmtime(path)),
        "playlist": playlist, "mode": mode, "size": size, "map": map_name(head.get("MapName")),
        "season": (meta.get("season") or {}).get("number"),
        "duration": round(play[-1], 1), "overtime": header["ot"] is not None, "forfeit": bool(head.get("bForfeit")),
        "score": score, "winner": winner, "players": players, "events": events,
        "pickups": {k: dict(v) for k, v in pickups.items()},
        "shots": seen["shots"], "routes": seen["routes"], "hits": seen["touches"], "under": seen["under"], "kicks": seen["kicks"],
        "possession": _time_split(mods, "possession", "possession_state"),
        "ball_half": _time_split(mods, "ball_half", "field_half"),
        "ball_third": _time_split(mods, "ball_third", "field_third"),
    }
    library.fair(summary)
    flown = psychos(events, seen["touches"], header, rows, {p["id"]: p["team"] for p in players})
    for p in players:
        p["s"]["psychos"] = flown[p["id"]]
    hj = json.dumps(header, separators=(",", ":")).encode()
    hj += b" " * (-len(hj) % 4)
    blob = gzip.compress(struct.pack("<I", len(hj)) + hj + rows.tobytes(), 6)
    return summary, blob
