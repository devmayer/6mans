"""What each game adds to the leaderboard and the records wall. Only good things: nobody's mistakes are ranked."""

# Each player's numbers for one game, in this order. static/board.js gets the list with the data.
KEYS = ("score", "goals", "assists", "saves", "shots", "demos", "boost_stolen", "avg_speed", "pct_supersonic", "high_aerials", "flip_resets", "on_ball", "held", "psychos")


def entry(g, match):
    known = {p["id"]: p["id"].split(":", 1)[1] for p in g["players"] if p["id"].startswith("discord:")}
    best = {}

    def feat(kind, who, value, rt, more=True):
        """Keep one per kind: the game's best."""
        if who in known and value is not None and (kind not in best or (value > best[kind][1]) == more and value != best[kind][1]):
            best[kind] = [known[who], value, rt]

    for e in g["events"]:
        if e["k"] == "goal":
            feat("goal", e["p"], round(e["speed"]), e["rt"])
    for s in g.get("shots", []):
        if s["out"] == "goal":
            feat("high", s["p"], s["hit"][2], s["rt"])
            feat("odds", s["p"], s["xg"], s["rt"], False)
        elif s.get("by"):
            feat("save", s["by"], s["xg"], s["rt"])
    for who, rt, swing in g.get("hits", []):
        feat("play", who, swing, rt)
    return {"g": g["id"], "m": match, "e": g["epoch"], "n": g["size"], "d": round(g["duration"]),
            "p": [[known[p["id"]], None if g["winner"] is None else int(g["winner"] == p["team"]), round(p["s"]["time"]),
                   *(None if p["s"].get(k) is None else round(p["s"][k], 1) for k in KEYS)] for p in g["players"] if p["id"] in known],
            "f": {k: v for k, v in best.items()}}


def ranked(line, uid):
    """The same numbers for a ranked game someone added themself. Only for the player who added it: nobody else in the lobby
    asked to be ranked. Nothing for any other kind of game."""
    me = line.get("me")
    if not str(line.get("playlist") or "").startswith("Ranked ") or not me:
        return None
    return {"g": line["id"], "e": line["epoch"], "n": line["size"], "d": round(line["duration"]), "l": line["playlist"].removeprefix("Ranked "), "f": {},
            "p": [[uid, None if line.get("winner") is None else int(line["winner"] == line["team"]), round(me["time"]),
                   *(None if me.get(k) is None else round(me[k], 1) for k in KEYS)]]}
