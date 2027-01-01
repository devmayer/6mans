import csv
import io
import json
import sqlite3

import pytest

from inhouse.engine import TIE, Engine, QueueError
from inhouse.rating import SIGMA_MIN, update
from tests.test_engine import e, fill, live, queue, team  # noqa: F401


def play(e, q, winner, ids=(1, 2, 3, 4), gap=100):
    e.clock.now += gap
    mid = live(e, q, ids)
    e.set_result(mid, winner, "1")
    return mid


def board(e, q):
    return {p["id"]: (p["mmr"], p["wins"], p["losses"], p["ties"], p["streak"], p["peak"]) for p in e.leaderboard(q)}


def everything(e):
    return {t: [tuple(r) for r in e._all(f"SELECT * FROM {t}")] for t in ("matches", "match_players", "ratings", "edits", "audit", "votes")}


def quiet(e, **cfg):
    return queue(e, team_mode="random", **cfg)


# ---------- results ----------
def test_preview_changes_nothing_and_matches_the_real_thing(e):
    q = quiet(e)
    mids = [play(e, q, i % 2) for i in range(5)]
    before, told = everything(e), []
    e.listeners.append(lambda *a: told.append(a))
    p = e.preview(lambda: e.set_result(mids[0], 1, "1"))
    assert everything(e) == before and told == []
    assert p["matches"] == 5 and len(p["players"]) == 4
    old = board(e, q)
    e.set_result(mids[0], 1, "1")
    new = board(e, q)
    for x in p["players"]:
        assert x["mmr"] == [old[x["id"]][0], new[x["id"]][0]]
        assert x["record"][1] == list(new[x["id"]][1:4])


def test_too_many_later_matches(e, monkeypatch):
    monkeypatch.setattr("inhouse.corrections.MOST_REPLAYED", 3)
    q = quiet(e)
    mids = [play(e, q, 0) for _ in range(5)]
    before = everything(e)
    with pytest.raises(QueueError, match="4 later matches"):
        e.set_result(mids[0], 1, "1")
    assert everything(e) == before
    e.set_result(mids[1], 1, "1")


def test_replacing_a_player_is_as_if_they_had_played(e):
    """The result has to equal a second server where the right person played all along."""
    other = Engine(clock=type(e.clock)(), rng=None)
    for i in range(1, 21):
        other.upsert_user(i, f"P{i}")
    q, q2 = quiet(e), quiet(other)
    lineups = [((1, 2, 3, 4), 0), ((5, 2, 3, 6), 1), ((1, 5, 3, 4), 0), ((1, 5, 2, 6), 1)]
    mids = []
    for n, (ids, winner) in enumerate(lineups):
        mid = play(e, q, winner, ids)
        mids.append(mid)
        sides = {p["user_id"]: p["team"] for p in e.players(mid)}
        other.clock.now = e.clock.now
        real = [5 if n == 0 and i == 1 else i for i in ids]
        mid2 = live(other, q2, real)
        for i, r in zip(ids, real):
            other._run("UPDATE match_players SET team=? WHERE match_id=? AND user_id=?", sides[str(i)], mid2, str(r))
        other.set_result(mid2, winner, "1")
    e.replace_player(mids[0], 1, 5, "1")
    a, b = board(e, q), board(other, q2)
    assert a == b
    exact = lambda x: {r["user_id"]: (round(r["mmr"], 6), round(r["sigma"], 6)) for r in x._all("SELECT * FROM ratings WHERE wins+losses>0")}
    assert exact(e) == exact(other)
    assert "1" not in e._ids(mids[0]) and "5" in e._ids(mids[0])


def test_replacing_with_someone_new(e):
    q = quiet(e)
    mid = play(e, q, 0)
    old = board(e, q)
    e.replace_player(mid, 1, 9, "1")
    new = board(e, q)
    assert "1" not in new and new["9"][:4] == old["1"][:4]
    assert round(e.mmr(q, 1)) == 600
    for bad, why in (((2, 3), "already played"), ((7, 8), "isn't in that match")):
        with pytest.raises(QueueError, match=why):
            e.replace_player(mid, *bad, "1")
    running = live(e, q)
    with pytest.raises(QueueError, match="still on"):
        e.replace_player(running, 1, 8, "1")


def history(e, q):
    """Two matches from an old bot that moved people by 27 a game."""
    P = lambda team, before, d: [(str(u), f"P{u}", t, b, b + (d if t == team else -d)) for u, t, b in before]
    one = P(0, [(1, 0, 1000.0), (2, 0, 1000.0), (3, 1, 1000.0), (4, 1, 1000.0)], 27)
    two = P(1, [(1, 0, 1027.0), (3, 0, 973.0), (2, 1, 1027.0), (4, 1, 973.0)], 27)
    e.import_history({"Test": [{"id": 1, "at": 10.0, "winner": 0, "players": one},
                               {"id": 2, "at": 20.0, "winner": 1, "players": two}]}, "1")


def test_old_bot_matches_keep_their_size_of_change(e):
    q = quiet(e)
    history(e, q)
    start = board(e, q)
    assert start["2"][0] == 1054 and start["3"][0] == 946
    e.set_result(1, 1, "1")
    assert {u: r[0] for u, r in board(e, q).items()} == {"1": 946, "2": 1000, "3": 1000, "4": 1054}
    e.set_result(1, TIE, "1")
    assert {u: r[0] for u, r in board(e, q).items()} == {"1": 973, "2": 1027, "3": 973, "4": 1027}
    e.set_result(1, 0, "1")  # and all the way back
    assert board(e, q) == start
    e.replace_player(1, 1, 5, "1")
    now = board(e, q)
    # Player 5 was new, so starts from this queue's starting MMR and still gains 27.
    assert now["5"][0] == 627 and now["1"][:3] == (973, 0, 1)
    e.set_result(1, None, "1")
    assert "5" not in board(e, q) and e.match(1)["phase"] == "cancelled"
    with pytest.raises(QueueError, match="old bot"):
        e.set_result(1, 0, "1")


def test_old_and_new_matches_replay_together(e):
    q = quiet(e)
    history(e, q)
    mid = play(e, q, 0)
    change = {p["user_id"]: p["after"] - p["before"] for p in e.players(mid)}
    e.set_result(1, 1, "1")
    again = {p["user_id"]: p for p in e.players(mid)}
    assert {u: round(p["before"]) for u, p in again.items()} == {"1": 946, "2": 1000, "3": 1000, "4": 1054}
    assert change and all((p["after"] > p["before"]) == (change[u] > 0) for u, p in again.items())
    assert {u: r[0] for u, r in board(e, q).items()} == {u: round(p["after"]) for u, p in again.items()}


# ---------- editing stats ----------
def edit(e, q, uids, **changes):
    b = e.board(q)
    return e.apply_edits(b, e.plan_edits(b, uids, changes), "1", "test")


def test_edit_stats(e):
    q = quiet(e)
    play(e, q, 0)
    winner = next(u for u, r in board(e, q).items() if r[1])
    edit(e, q, [winner], wins=("add", 4), mmr=("set", 900), streak=("set", 5), mvps=("add", 2))
    n = e._numbers(e.board(q), winner)
    assert (n["wins"], n["games"], n["mmr"], n["peak"], n["streak"], n["best_streak"], n["mvps"]) == (5, 5, 900, 900, 5, 5, 2)
    assert e.profile(winner)["queues"][0]["mvps"] == 2
    assert "Wins 1 to 5" in e.audit_log()[0]["action"] and "(test)" in e.audit_log()[0]["action"]
    # Later matches carry on from the edit.
    e.clock.now += 50
    mid = live(e, q)
    e.set_result(mid, next(p["team"] for p in e.players(mid) if p["user_id"] == winner), "1")
    n = e._numbers(e.board(q), winner)
    assert (n["wins"], n["streak"], n["best_streak"]) == (6, 6, 6) and n["mmr"] > 900
    edit(e, q, [winner], peak=("reset", 0), losses=("set", 3), ties=("set", 1))
    n = e._numbers(e.board(q), winner)
    assert n["peak"] == n["mmr"] and n["games"] == 10
    for bad, why in (({"wins": ("set", -1)}, "below zero"), ({"games": ("set", 2)}, "below zero"),
                     ({"games": ("set", 50), "ties": ("set", 1)}, "don't add up"), ({"peak": ("set", 5)}, "lower than MMR"),
                     ({"mmr": ("set", 10 ** 6)}, "out of range"), ({"rank": ("set", 1)}, "Pick a stat"),
                     ({"wins": ("set", float("nan"))}, "sensible")):
        with pytest.raises(QueueError, match=why):
            edit(e, q, [winner], **bad)
    edit(e, q, [winner], games=("add", 2))
    assert e._numbers(e.board(q), winner)["ties"] == 3


def test_edit_someone_who_never_played(e):
    q = quiet(e)
    edit(e, q, [9], wins=("set", 3), mmr=("set", 700))
    assert board(e, q)["9"][:2] == (700, 3)


def test_edit_several_and_skip_changed(e):
    q = quiet(e)
    play(e, q, 0)
    b = e.board(q)
    plan = e.plan_edits(b, [1, 2, 3, 4], {"mmr": ("multiply", 1.1)})
    edit(e, q, [2], mmr=("add", 1))
    assert e.apply_edits(b, plan, "1", "web") == ["P2"]
    assert e._numbers(b, "1")["mmr"] == plan[0]["after"]["mmr"]


def test_csv_round_trip(e):
    q = quiet(e)
    e.upsert_user(1, "=cmd()")
    play(e, q, 0)
    text = e.stats_sheet(q)
    assert "'=cmd()" in text and e.read_sheet(q, text) == ([], [])
    rows = list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))
    rows[0]["mmr"], rows[1]["wins"], rows[1]["games"] = "777", "5", str(5 + int(rows[1]["losses"]))
    first, second, third = (r["player_id"][1:] for r in rows[:3])

    def write(delimiter=","):
        out = io.StringIO()
        w = csv.DictWriter(out, rows[0].keys(), delimiter=delimiter)
        w.writeheader()
        w.writerows(rows)
        return out.getvalue()
    for d in ",;":
        plan, skipped = e.read_sheet(q, write(d))
        assert [p["id"] for p in plan] == [first, second] and not skipped
    edit(e, q, [second], mmr=("add", 5))
    plan, skipped = e.read_sheet(q, write())
    assert [p["id"] for p in plan] == [first] and skipped == [e.user(second)["name"]]
    assert e.apply_edits(e.board(q), plan, "1", "CSV") == [] and board(e, q)[first][0] == 777
    rows[2]["wins"] = "lots"
    with pytest.raises(QueueError, match="must be a number"):
        e.read_sheet(q, write())
    with pytest.raises(QueueError, match="Download to edit"):
        e.read_sheet(q, "a,b\n1,2")
    with pytest.raises(QueueError, match="twice"):
        e.read_sheet(q, text + "\r\n".join(text.split("\r\n")[1:]))


# ---------- the most one match can move someone ----------
def test_past_matches_are_worked_out_again_once(tmp_path, monkeypatch):
    path = str(tmp_path / "old.db")
    from tests.test_engine import Clock
    monkeypatch.setattr("inhouse.rating.MOST", 1000)  # how it used to be
    e = Engine(path, clock=Clock())
    for i in range(1, 5):
        e.upsert_user(str(i), f"p{i}")
    q = quiet(e)
    for i in range(4):
        play(e, q, 0)
    e.set_mmr(q, "3", 1234, "1")  # set by hand, so it stays
    e._run("DELETE FROM meta WHERE key='capped'")
    changes = lambda e: [abs(r["after"] - r["before"]) for r in e._all("SELECT * FROM match_players WHERE after IS NOT NULL")]
    records = {u: x[1:5] for u, x in board(e, q).items()}
    assert max(changes(e)) > 45
    monkeypatch.undo()
    e.db.close()
    e = Engine(path, clock=Clock())
    assert max(changes(e)) <= 30 + 1e-6
    assert {u: x[1:5] for u, x in board(e, q).items()} == records and board(e, q)["3"][0] == 1234
    for uid in ("1", "2", "4"):  # each match still starts where the last one ended, and so does the leaderboard
        rows = e._all("SELECT before, after FROM match_players WHERE user_id=? AND after IS NOT NULL ORDER BY match_id", uid)
        assert all(abs(a["after"] - b["before"]) < 1e-6 for a, b in zip(rows, rows[1:]))
        assert abs(e.mmr(q, uid) - rows[-1]["after"]) < 1e-6
    assert e.audit_log(1)[0]["actor"] == "The bot"
    before = everything(e)
    e.db.close()
    assert everything(Engine(path, clock=Clock())) == before  # only once


# ---------- MMR options ----------
def test_variance_and_static():
    s = SIGMA_MIN
    teams = [[(1100.0, s)], [(1000.0, s)]]
    won = update(teams, (1, 0), 25, 0, 1600)
    assert round(won[0][0][0] - 1100, 1) == 23.2  # the example in NeatQueue's guide
    assert update(teams, (1, 0), 25, 0, 200)[0][0][0] < won[0][0][0]
    fixed = update([[(1500.0, 8)], [(900.0, s)]], (1, 0), 25, 0, 1600, static=True)
    assert (fixed[0][0][0], fixed[1][0][0]) == (1525, 875)
    assert update(teams, (.5, .5), 25, 0, static=True)[0][0][0] == 1100


# ---------- sharing stats ----------
def test_link_two_queues(e):
    a, b = quiet(e), quiet(e, mmr_change=20)
    e.update_queue(b, "1", name="Other")
    play(e, a, 0)
    e.link_stats(b, "test", "1")
    assert board(e, a) == board(e, b) != {}
    play(e, b, 1)
    assert board(e, a) == board(e, b) and sum(r[1] for r in board(e, a).values()) == 4
    assert len(e.profile(1)["queues"][0]["graph"]) == 2
    e.new_season(a, "1")
    assert e.queue(b)["season"] == 2
    e.link_stats(b, None, "1")
    assert board(e, b) == {} and e.queue(b)["season"] == 1
    # A result from the time they were linked still corrects the stats it counted towards.
    e.set_result(2, 0, "1")
    assert e.leaderboard(a, 1)[0]["wins"] in (1, 2) and board(e, b) == {}
    with pytest.raises(QueueError, match="already uses"):
        e.link_stats(b, None, "1")
    live(e, b)
    with pytest.raises(QueueError, match="active matches"):
        e.link_stats(b, "Test", "1")


def test_serverwide(e):
    a, b = quiet(e), quiet(e)
    e.update_queue(b, "1", name="Other")
    play(e, a, 0)
    e.serverwide_stats("Everyone", "1")
    assert board(e, a) == board(e, b) == {}
    c = quiet(e)
    play(e, c, 0)
    assert board(e, a) == board(e, c) != {}
    with pytest.raises(QueueError, match="Server-wide"):
        e.link_stats(a, "Other", "1")
    e.serverwide_stats(None, "1")
    assert board(e, a) != {} and board(e, c) == {}
    assert {x["name"] for x in e.ladders()} >= {"Test", "Other", "Everyone"}
    e.link_stats(c, "Everyone", "1")
    assert board(e, c) != {}


def test_copy_move_merge(e):
    a, b = quiet(e), quiet(e)
    e.update_queue(b, "1", name="Other")
    play(e, a, 0)
    play(e, b, 1)
    A, B, first, second = a, b, board(e, a), board(e, b)
    e.transfer(A, B, "merge", "highest", "1")
    now = board(e, b)
    assert board(e, a) == first
    assert all(now[u][0] == max(first[u][0], second[u][0]) and now[u][1] + now[u][2] == 2 for u in now)
    e.transfer(A, B, "copy", "average", "1")
    assert {u: r[:4] for u, r in board(e, b).items()} == {u: r[:4] for u, r in first.items()}
    e.transfer(B, A, "move", "average", "1")
    assert board(e, b) == {} and {u: r[:4] for u, r in board(e, a).items()} == {u: r[:4] for u, r in first.items()}
    with pytest.raises(QueueError, match="nothing to move"):
        e.transfer(B, A, "move", "average", "1")
    with pytest.raises(QueueError, match="two different"):
        e.transfer(A, A, "copy", "average", "1")


def test_older_database_gets_ladders(tmp_path):
    db = sqlite3.connect(tmp_path / "old.db")
    db.executescript("""CREATE TABLE queues(id INTEGER PRIMARY KEY, name TEXT, config TEXT, season INTEGER DEFAULT 1,
      archived INTEGER DEFAULT 0, changed_at REAL DEFAULT 0, channel_id TEXT DEFAULT '', message_id TEXT DEFAULT '');
      INSERT INTO queues(id,name,config,season) VALUES(3,'Old','{"team_size": 2}',4);""")
    db.commit()
    db.close()
    for _ in range(2):
        eng = Engine(tmp_path / "old.db")
        q = eng.queue(3)
        assert (q["ladder"], q["season"], eng.ladder_board(3)[1]) == (3, 4, 4)
        eng.db.close()


# ---------- scoreboards ----------
def reading(e, mid, winner, picture, score=(3, 1), goals=1):
    return {"winner": winner, "score": list(score), "picture": picture, "stats": {
        p["user_id"]: {"score": 100 + p["slot"], "goals": goals, "assists": 0, "saves": 1, "shots": 2} for p in e.players(mid)}}


def test_scoreboards_score_a_series(e):
    q = quiet(e, best_of=3)
    mid = live(e, q)
    with pytest.raises(QueueError, match="off for this queue"):
        e.offer_game(mid, 1, reading(e, mid, 0, "a"))
    e.update_queue(q, "1", config={"scoreboards": True})
    n = e.offer_game(mid, 1, reading(e, mid, 0, "a"))
    assert e.vote_game(mid, 1, n, True) == e.vote_game(mid, 2, n, True) == "voted"
    assert len(e.match_view(e.match(mid))["votes"]["scoreboard"]["yes"]) == 2
    assert e.vote_game(mid, 3, n, True) == "counted"
    v = e.match_view(e.match(mid))
    assert [(g["winner"], g["score"]) for g in v["games"]] == [(0, [3, 1])] and v["reading"] is None and v["phase"] == "live"
    with pytest.raises(QueueError, match="already counted"):
        e.offer_game(mid, 1, reading(e, mid, 0, "a"))
    with pytest.raises(QueueError, match="already counted"):
        e.offer_game(mid, 1, reading(e, mid, 0, "b"))
    n = e.offer_game(mid, 1, reading(e, mid, 1, "c", goals=2))
    e.vote_game(mid, 1, n, False)
    assert e.vote_game(mid, 2, n, False) == "rejected" and len(e.match_view(e.match(mid))["games"]) == 1
    n = e.offer_game(mid, 9, reading(e, mid, 1, "d", goals=2), staff=True)
    with pytest.raises(QueueError, match="staff decide"):
        e.vote_game(mid, 1, n, True)
    assert e.vote_game(mid, 9, n, True, staff=True) == "counted"
    e.undo_game(mid, "9")
    assert len(e.match_view(e.match(mid))["games"]) == 1
    n = e.offer_game(mid, 9, reading(e, mid, 0, "e", goals=3), staff=True)
    e.vote_game(mid, 9, n, True, staff=True)
    m = e.match_view(e.match(mid))
    assert (m["phase"], m["winner"], m["score"]) == ("done", 0, [2, 0])
    assert m["players"][0]["game_stats"]["goals"] == 4 and "game_stats" not in e.leaderboard(q)[0]
    assert e.profile(1)["queues"][0]["game_stats"]["shots"] == 4
    e.replace_player(mid, 1, 9, "1")
    assert e.profile(9)["queues"][0]["game_stats"]["goals"] == 4
    e.set_result(mid, None, "1")
    assert e.season_games(q, 1) == {}


def test_scoreboards_mix_with_votes(e):
    q = quiet(e, best_of=5, scoreboards=True, scoreboard_votes=1)
    mid = live(e, q)
    n = e.offer_game(mid, 1, reading(e, mid, 1, "a"))
    with pytest.raises(QueueError, match="any more"):
        e.vote_game(mid, 2, n + 1, True)
    with pytest.raises(QueueError, match="not in this match"):
        e.offer_game(mid, 12, reading(e, mid, 1, "b"))
    assert e.vote_game(mid, 2, n, True) == "counted"
    e.offer_game(mid, 1, reading(e, mid, 1, "b", goals=2))
    for u in (1, 2, 3):
        e.vote(mid, u, "winner", "0")
    m = e.match_view(e.match(mid))
    assert m["phase"] == "done" and m["winner"] == 0 and m["score"] is None and m["reading"] is None
    with pytest.raises(QueueError, match="couldn't tell"):
        e.offer_game(live(e, q), 1, {"winner": None, "score": [1, 1], "stats": {}, "picture": "z"})
