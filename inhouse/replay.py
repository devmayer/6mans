"""Reads who did what from a Rocket League replay, using rrrocket (https://github.com/nickbabcock/rrrocket)."""
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import unicodedata
from contextlib import contextmanager
from pathlib import Path

from .blackbox import costly
from .rules import QueueError

log = logging.getLogger("inhouse.replay")
BIGGEST = 8_000_000  # a long 4v4 is about 3 MB
MOST = 7  # files at once: a full best of 7
one_at_a_time = threading.Lock()  # the server is small
BROKEN = "I couldn't read that replay. Is it a .replay file from Rocket League?"


jobs = []  # uploads being dealt with right now
keep = None  # Replay Copilot takes a copy here, to read in full once the game counts


@contextmanager
def job():
    """Marks an upload as in progress, from its download to the last game being counted."""
    jobs.append(1)
    try:
        yield
    finally:
        jobs.pop()


def parser():
    local = Path(__file__).parent.parent / "tools" / ("rrrocket.exe" if os.name == "nt" else "rrrocket")
    return os.environ.get("RRROCKET") or (str(local) if local.exists() else shutil.which("rrrocket"))


def parse(data):
    """The replay's summary: scores, and each player's stats. Skips the frame by frame part, so it's quick."""
    program = parser()
    if not program:
        raise QueueError("Reading replays isn't set up on this bot.")
    if len(data) > BIGGEST:
        raise QueueError("That file is too big to be a replay.")
    with one_at_a_time, tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "game.replay"
        path.write_bytes(data)
        try:
            ran = subprocess.run([program, str(path)], capture_output=True, timeout=20)
        except subprocess.TimeoutExpired:
            raise QueueError(BROKEN) from None
    if ran.returncode:
        log.info("rrrocket refused a file: %s", ran.stderr[:200])
        raise QueueError(BROKEN)
    return json.loads(ran.stdout)["properties"]


def plain(name):
    """A name without the things people vary: capitals, accents, spaces and symbols."""
    text = unicodedata.normalize("NFKD", name or "").casefold()
    return "".join(c for c in text if c.isalnum())


def match_names(names, players):
    """{row number: player} for names that clearly belong to one of the players."""
    known = [(p, {plain(p.get("ign")), plain(p["name"])} - {""}) for p in players]
    found = {}
    tests = (lambda a, b: a == b, lambda a, b: min(len(a), len(b)) >= 3 and (a in b or b in a))  # clan tags
    for same in tests:
        for i, name in enumerate(names):
            if i in found or not plain(name):
                continue
            taken = {p["id"] for p in found.values()}
            fits = [p for p, called in known if p["id"] not in taken and any(same(plain(name), c) for c in called)]
            if len(fits) == 1:
                found[i] = fits[0]
    return found


def interpret(props, players):
    """The same shape a screenshot gives, plus when it was played and whether every player was recognised."""
    try:
        rows = [{"name": str(s["Name"])[:32], "team": int(s["Team"]),
                 **{k.lower(): max(0, min(int(s.get(k, 0)), 9999)) for k in ("Score", "Goals", "Assists", "Saves", "Shots")}}
                for s in props.get("PlayerStats", []) if not s.get("bBot") and s.get("Team") in (0, 1)][:16]
        score = [max(0, int(props.get(f"Team{t}Score", 0))) for t in (0, 1)]
        winner = props.get("WinningTeam") if props.get("bForfeit") else None
        started = int(props.get("MatchStartEpoch") or 0) or None
        ident = str(props.get("MatchGUID") or props.get("Id") or "")
        length = float(props.get("TotalSecondsPlayed") or 0)
    except (KeyError, TypeError, ValueError):
        raise QueueError(BROKEN) from None
    if not rows or not ident.isalnum():
        raise QueueError("That replay has no player stats in it. Save it from the end of the game.")
    if winner not in (0, 1):
        winner = None if score[0] == score[1] else int(score[1] > score[0])

    found = match_names([r["name"] for r in rows], players)
    same = sum(rows[i]["team"] == p["team"] for i, p in found.items())
    swapped = len(found) - same > same
    if swapped:  # they played as the other colours
        score.reverse()
        winner = None if winner is None else 1 - winner
        for r in rows:
            r["team"] = 1 - r["team"]
    if found:  # one stranger and one missing player on a team are the same person
        for team in (0, 1):
            taken = {p["id"] for p in found.values()}
            left = [i for i, r in enumerate(rows) if r["team"] == team and i not in found]
            missing = [p for p in players if p["team"] == team and p["id"] not in taken]
            if len(left) == len(missing) == 1:
                found[left[0]] = missing[0]
    for i, r in enumerate(rows):
        r["id"] = found[i]["id"] if i in found else None
    fits = sum(rows[i]["team"] == p["team"] for i, p in found.items())
    return {"score": score, "winner": winner, "picture": f"replay:{ident}", "swapped": swapped, "replay": True, "at": started,
            "fits": fits, "sure": fits == len(players) == len(rows) and (length >= 295 or bool(props.get("bForfeit"))),
            "stats": {r["id"]: {k: r[k] for k in ("score", "goals", "assists", "saves", "shots")} for r in rows if r["id"]},
            "rows": rows}


def read(data, players, full=False):
    """full: also pass a copy to Replay Copilot, which only the bot's home server has."""
    with costly(f"Reading a {len(data) / 1_000_000:.1f} MB replay"):
        reading = interpret(parse(data), players)
        if keep and full:
            try:
                keep(data, reading)
            except OSError as error:  # a full disk must not stop a match from being scored
                log.warning("Couldn't keep a copy for Replay Copilot: %s", error)
        return reading
