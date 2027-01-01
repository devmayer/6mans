"""Bring in a leaderboard exported from NeatQueue. Stop the bot first, then:

    python -m inhouse.importer "leaderboard.csv" --queue 6Mans --start 1000

It can be run again with a newer export until the queue has finished matches here.

A match history export works too. Say which queue here each of its queues belongs to:

    python -m inhouse.importer "history.csv" --history --queue "6Mans=6Mans" --queue "4mans=4Mans"
"""
import argparse
import csv
import re
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from .engine import Engine, QueueError


def read(path):
    players = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        for line, row in enumerate(csv.DictReader(f), 2):
            try:
                uid = re.sub(r"\D", "", row["Player ID"])  # exported as ="123" so spreadsheets keep every digit
                if not 17 <= len(uid) <= 20:
                    raise ValueError("no Discord ID")
                wins, losses = int(row["Wins"]), int(row["Losses"])
                players.append({
                    "id": uid, "name": row["Player Name"].strip() or "Unknown", "mmr": float(row["MMR"]),
                    "wins": wins, "losses": losses, "ties": max(0, int(row["Total Games"]) - wins - losses),
                    "streak": int(row["Streak"]), "best_streak": int(row["Peak Streak"]),
                    "peak": float(row["Peak MMR"])})
            except (KeyError, TypeError, ValueError) as exc:
                raise QueueError(f"Line {line} of the file can't be read: {exc}. Nothing was imported.") from None
    if not players or len({p["id"] for p in players}) != len(players):
        raise QueueError("The file is empty or lists someone twice. Nothing was imported.")
    return players


def read_history(path, names):
    """Matches by queue here, oldest first. Times in the file are UTC."""
    found, ladders = {}, {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for line, row in enumerate(csv.DictReader(f), 2):
            try:
                mid, team, result = int(row["Match #"]), int(row["Team"]) - 1, row["Result"]
                uid, before = row["Player ID"].strip(), float(row["MMR"])
                if mid < 1 or team not in (0, 1) or result not in ("Win", "Loss") or not re.fullmatch(r"\d{17,20}", uid):
                    raise ValueError("unexpected value")
                at = datetime.strptime(row["Date"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=UTC).timestamp()
                winner = team if result == "Win" else 1 - team
                m = found.setdefault(mid, {"id": mid, "at": at, "winner": winner, "queue": row["Queue"], "players": []})
                if (m["at"], m["winner"], m["queue"]) != (at, winner, row["Queue"]):
                    raise ValueError("it disagrees with the rest of the match")
                name = re.sub(r"\\(\W|_)", r"\1", row["Player"]).strip() or "Unknown"  # undo Discord's escaping
                m["players"].append((uid, name, team, before, before + float(row["MMR Change"])))
            except (KeyError, TypeError, ValueError) as exc:
                raise QueueError(f"Line {line} of the file can't be read: {exc}. Nothing was imported.") from None
    for m in sorted(found.values(), key=lambda m: (m["at"], m["id"])):
        teams = [sum(p[2] == t for p in m["players"]) for t in (0, 1)]
        if teams[0] != teams[1] or len({p[0] for p in m["players"]}) != len(m["players"]):
            raise QueueError(f"Match #{m['id']} doesn't have two full teams. Nothing was imported.")
        if m["queue"] not in names:
            raise QueueError(f'Say where "{m["queue"]}" goes with --queue "{m["queue"]}=NAME". Nothing was imported.')
        ladders.setdefault(names[m["queue"]], []).append(m)
    if not ladders:
        raise QueueError("The file is empty. Nothing was imported.")
    return ladders


def main(argv=None):
    parser = argparse.ArgumentParser(prog="inhouse.importer", description="Import a NeatQueue leaderboard or match history")
    parser.add_argument("file")
    parser.add_argument("--queue", required=True, action="append", help="queue to import into, or OLD=NEW with --history")
    parser.add_argument("--history", action="store_true", help="the file is a match history")
    parser.add_argument("--start", type=int, help="new starting MMR for that queue and others of 2+ players a team")
    parser.add_argument("--db", default="data/inhouse.db")
    args = parser.parse_args(argv)
    if not Path(args.db).exists():
        raise SystemExit(f"There's no database at {args.db}.")
    engine = Engine(args.db)
    with closing(engine.db):
        try:
            if args.history:
                ladders = read_history(args.file, dict(q.partition("=")[::2] for q in args.queue))
                changed = engine.import_history(ladders, "import")
                print(f"Imported {sum(map(len, ladders.values()))} matches.")
                for name, who, old, new in changed:
                    print(f"  {name}: {who} {'new' if old is None else old} -> {new}")
                return
            players = read(args.file)
            queue = next((q for q in engine.queues() if q["name"].lower() == args.queue[0].lower()), None)
            if not queue:
                raise QueueError(f"There's no queue called {args.queue[0]}.")
            with engine.tx():
                engine.import_ratings(queue["id"], players, "import")
                # Placements would push everyone with few games to the bottom of the board.
                engine.update_queue(queue["id"], "import", config={"placements": 0})
                if args.start is not None:
                    # Team queues share a scale: skill in one sets a fair start in the others.
                    for q in engine.queues():
                        if engine.queue_view(q)["config"]["team_size"] > 1:
                            engine.update_queue(q["id"], "import", config={"start_mmr": args.start})
        except QueueError as exc:
            raise SystemExit(str(exc)) from None
    print(f"Imported {len(players)} players into {queue['name']}.")


if __name__ == "__main__":
    main()
