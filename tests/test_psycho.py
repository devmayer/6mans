"""Psychos: off your own backboard, the length of the field, and in."""
import array
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "inhouse" / "lab"))
pytest.importorskip("subtr_actor")
import ingest  # noqa: E402


def game(hits, path, team=0):
    """path: [(second, y, z)] of the ball, from blue's side."""
    way = 1 if team == 0 else -1
    times = [i * 100 for i in range(101)]
    rows = array.array("h")
    for t in times:
        a = max((p for p in path if p[0] * 1000 <= t), key=lambda p: p[0])
        b = min((p for p in path if p[0] * 1000 >= t), key=lambda p: p[0])
        k = (t / 1000 - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 0
        rows.extend((0, round(a[1] + k * (b[1] - a[1])) * way, round(a[2] + k * (b[2] - a[2]))))
    goal = {"k": "goal", "p": "me", "team": team, "rt": 10.0, "tags": []}
    count = ingest.psychos([goal], [[who, t, 0] for who, t in hits], {"t": times, "stride": 3}, rows, {"me": team, "mate": team, "foe": 1 - team})
    assert ("psycho" in goal["tags"]) == bool(count["me"])
    return count["me"]


WALL = [(0, 2000, 300), (4, -4950, 1200), (6, -3000, 600), (10, 5200, 300)]


@pytest.mark.parametrize("team", (0, 1))
def test_a_psycho_counts_for_both_teams(team):
    assert game([("foe", 1), ("me", 6)], WALL, team) == 1


def test_a_defender_touching_it_on_the_line_does_not_undo_it():
    assert game([("foe", 1), ("me", 6), ("foe", 9.9)], WALL) == 1


@pytest.mark.parametrize("hits, path", (
    ([("foe", 1), ("me", 6), ("mate", 8)], WALL),  # someone else finished it
    ([("foe", 1), ("mate", 5), ("me", 6)], WALL),  # passed after the wall
    ([("foe", 1), ("me", 6), ("me", 8)], WALL),  # carried up, not one hit
    ([("foe", 1), ("me", 6)], [(0, 2000, 300), (4, -4950, 200), (6, -3000, 600), (10, 5200, 300)]),  # too low to be off the backboard
    ([("foe", 1), ("me", 6)], [(0, 2000, 300), (4, -3500, 1200), (6, -3000, 600), (10, 5200, 300)]),  # never reached the wall
    ([("foe", 1), ("me", 6)], [(0, 2000, 300), (4, -4950, 1200), (6, -3000, 100), (10, 5200, 300)]),  # rolled before the hit
))
def test_other_long_goals_do_not(hits, path):
    assert game(hits, path) == 0


def test_a_pickup_reported_twice_counts_once():
    took = lambda pad, n, t: {"pad_id": pad, "time": t, "kind": {"PickedUp": {"sequence": n}}}
    back = {"pad_id": "a", "time": 15, "kind": "Available"}
    events = [took("a", 1, 5), took("b", 1, 6), took("a", 1, 14), back, took("a", 3, 16)]
    assert ingest.once(events) == [events[0], events[1], back, events[4]]
