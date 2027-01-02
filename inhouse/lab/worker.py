"""Reads one replay frame by frame, in a process of its own, so all the memory it takes is given back when it ends.

python worker.py job.json, where the job says which replay, who played, and where to write the answers.
"""
import gzip
import hashlib
import json
import os
import re
import sys
from pathlib import Path

try:  # if the server runs out of memory, Linux should stop this and never the bot
    Path("/proc/self/oom_score_adj").write_text("1000")
    os.nice(15)
except (OSError, AttributeError):
    pass

import numpy as np  # noqa: E402  (the lines above come first on purpose)

import board  # noqa: E402
import ingest  # noqa: E402
import learn  # noqa: E402
import library  # noqa: E402

HEAVY = ("events", "pickups", "shots", "routes", "hits", "under", "kicks")  # what a series page doesn't need


def who_is_who(players, rows):
    """{id in the replay: (id on the site, name)}. Players nobody recognised lose their account ID, which isn't ours to show."""
    out, left = {}, [r for r in rows if r["id"]]
    for p in players:
        if p["platform"] == "local":
            continue
        fits = [r for r in left if r["name"] == p["name"][:32]]
        if len(fits) == 1:
            out[p["id"]] = f"discord:{fits[0]['id']}", fits[0]["called"]
        else:
            guest = library.guest(p["id"])  # some private matches have the account ID where the name should be
            out[p["id"]] = guest, library.unnamed(guest) if p["name"] == p["id"].split(":", 1)[1] else p["name"]
    return out


def mark(account):
    """A fingerprint of an account ID. It lets a rank find its player without the site keeping the ID itself."""
    return hashlib.sha256(f"6mans:{account}".encode()).hexdigest()[:32]


def renamed(text, ids):
    """IDs are whole strings in the JSON, as keys and as values."""
    if not ids:
        return text
    found = re.compile("|".join(re.escape(json.dumps(i)) for i in ids))
    return found.sub(lambda m: json.dumps(ids[json.loads(m[0])]), text)


def packed(head, rows):
    """The same numbers in an order that squeezes a third smaller: one column at a time, as the change from the frame
    before, with all the low bytes first. loadFrames in static/replay.js puts them back."""
    table = np.frombuffer(rows, "<i2").reshape(head["n"], head["stride"])
    change = np.diff(table, axis=0, prepend=np.zeros((1, head["stride"]), "<i2")).T.astype("<i2").copy()
    pairs = change.view("u1").reshape(-1, 2)
    text = json.dumps({**head, "pack": 1}, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    return gzip.compress(len(text).to_bytes(4, "little") + text + pairs[:, 0].tobytes() + pairs[:, 1].tobytes(), 9)


def main(job):
    learn.use(job.get("model", ""))
    lessons = {}
    summary, blob = ingest.parse(job["replay"], lessons)
    library.possession(summary)
    known = who_is_who(summary["players"], job["rows"])
    ids = {old: new for old, (new, _) in known.items()}
    for p in summary["players"]:
        p["name"] = known.get(p["id"], (0, p["name"]))[1]
        p["party"] = None  # another account ID
    mid = job["match"]  # None for a player's own game, which keeps its real playlist
    summary.update(id=job["guid"], playlist=job["queue"] or summary["playlist"], title=f"Match #{mid}" if mid else "", site=mid)
    summary = json.loads(renamed(json.dumps(summary), ids))

    raw = gzip.decompress(blob)
    size = int.from_bytes(raw[:4], "little")
    blob = packed(json.loads(renamed(raw[4:4 + size].decode(), ids)), raw[4 + size:])

    tight = {"separators": (",", ":")}
    people = [p["id"].split(":", 1)[1] for p in summary["players"] if p["id"].startswith("discord:")]
    out = Path(job["out"])
    (out / "frames").write_bytes(blob)
    if lessons.get("rows"):
        learn.save(out / "lessons.npz", lessons)
    (out / "answer.json").write_text(json.dumps({
        "epoch": summary["epoch"],
        "summary": json.dumps(summary, **tight),
        "slim": json.dumps({**{k: v for k, v in summary.items() if k not in HEAVY}, "goals": [[e["team"], *e.get("clock", [0, 1])] for e in summary["events"] if e["k"] == "goal"]}, **tight),
        "board": json.dumps(board.entry(summary, mid), **tight) if mid else "",
        "marks": {mark(old): new.split(":", 1)[1] for old, new in ids.items() if mid and new.startswith("discord:")},
        "rows": {uid: json.dumps({**library.row(summary, f"discord:{uid}"), "site": mid}, **tight) for uid in people},
    }), encoding="utf-8")


if __name__ == "__main__":
    main(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
