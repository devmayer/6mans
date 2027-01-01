import pytest

from inhouse import importer
from inhouse.engine import Engine, QueueError
from inhouse.rating import SIGMA_MIN, SIGMA_START, settled

A, B = "100000000000000001", "100000000000000002"
HEAD = ("Rank,Player Name,IGN,MMR,Wins,Losses,Total Games,Win Rate,Streak,Peak MMR,Peak Streak,Player ID,"
        "Stats Key,Row Version\n")
CSV = HEAD + (f'1,"Yz †",,1149.35,5,1,6,83.3%,3,1160.5,4,"=""{A}""","6Mans","v1"\n'
              f'2,"Kc",,818.59,2,9,11,18.2%,-4,1000,1,"=""{B}""","6Mans","v2"\n')


@pytest.fixture
def setup(tmp_path):
    db, file = tmp_path / "t.db", tmp_path / "board.csv"
    e = Engine(db)
    for name, size in (("6Mans", 3), ("4Mans", 2), ("1s", 1)):
        e.create_queue(name, {"team_size": size, "ready_seconds": 0, "best_of": 1}, "1")
    e.upsert_user(A, "Current name")
    file.write_text(CSV, encoding="utf-8-sig")
    return e, lambda: importer.main([str(file), "--queue", "6mans", "--start", "1000", "--db", str(db)]), file


def test_import_then_play_and_undo(setup):
    e, run, _ = setup
    run()
    run()  # a second import replaces the first
    top, low = e.leaderboard(1)
    assert (top["name"], top["mmr"], top["peak"], top["wins"], top["losses"], top["streak"], top["best_streak"]) == \
        ("Current name", 1149, 1160, 5, 1, 3, 4)
    assert (low["name"], low["streak"], low["losses"]) == ("Kc", -4, 9)
    assert top["placement"] is None
    starts = [e.queue_view(q)["config"]["start_mmr"] for q in e.queues()]
    assert starts == [1000, 1000, 600]

    others = [str(100000000000000010 + i) for i in range(4)]
    for u in others:
        e.upsert_user(u, u)
    for u in (A, B, *others):
        e.join(1, u)
    mid = e.active_match_of(A)["id"]
    team = next(p["team"] for p in e.players(mid) if p["user_id"] == A)
    before = e.rating(1, A)
    e.set_result(mid, team, "1")
    me = next(p for p in e.leaderboard(1) if p["id"] == A)
    assert (me["wins"], me["losses"], me["streak"], me["best_streak"]) == (6, 1, 4, 4) and e.mmr(1, A) > before[0]
    with pytest.raises(SystemExit, match="already has matches"):
        run()
    e.set_result(mid, None, "1")  # undone: back to exactly what was imported
    me = next(p for p in e.leaderboard(1) if p["id"] == A)
    assert e.rating(1, A) == before and (me["wins"], me["streak"], me["peak"]) == (5, 3, 1160)


def test_a_bad_file_changes_nothing(setup):
    e, run, file = setup
    file.write_text(CSV + '3,"X",,oops,1,1,2,50%,1,1000,1,"=""100000000000000003""","6Mans","v3"\n', encoding="utf-8")
    with pytest.raises(SystemExit, match="Line 4"):
        run()
    file.write_text(CSV + CSV[len(HEAD):], encoding="utf-8")
    with pytest.raises(SystemExit, match="twice"):
        run()
    assert e.leaderboard(1) == []


def test_uncertainty_shrinks_with_games():
    assert settled(0) == SIGMA_START and settled(1) > settled(10) > settled(29) >= SIGMA_MIN


def test_match_history(setup, tmp_path):
    e, run_board, _ = setup
    run_board()
    p = [A, B, *(str(100000000000000010 + i) for i in range(4))]
    e.upsert_user("1", "Tester")
    e.join(3, "1")
    e.join(3, A)
    test = e.active_match_of(A)["id"]
    e.set_result(test, None, "1")
    rows, mmr = [], dict.fromkeys(p, 1000.0)

    def match(mid, queue, date, winner):
        for i, u in enumerate(p):
            won = i // 3 == winner
            rows.append(f'{mid},"{queue}","{date}",{i // 3 + 1},"Team {i // 3 + 1}","{"Win" if won else "Loss"}","P\\_{i}","{u}",{mmr[u]},{30 if won else -30}')
            mmr[u] += 30 if won else -30
    match(1, "6mans", "2026-12-20 23:03:42", 0)
    mmr = dict.fromkeys(p, 1000.0)
    match(3, "6Mans", "2026-12-24 01:00:00", 0)
    match(4, "6Mans", "2026-12-24 02:00:00", 0)
    match(5, "6Mans", "2026-12-24 03:00:00", 1)
    file = tmp_path / "history.csv"
    file.write_text("Match #,Queue,Date,Team,Team Name,Result,Player,Player ID,MMR,MMR Change\n" + "\n".join(rows), encoding="utf-8")
    args = [str(file), "--history", "--queue", "6Mans=6Mans", "--db", str(tmp_path / "t.db")]
    with pytest.raises(SystemExit, match='"6mans"'):
        importer.main(args)
    assert not e.history()
    args += ["--queue", "6mans=Before reset"]
    importer.main(args)
    importer.main(args)  # again, without doubling anything
    assert [m["id"] for m in e.history()] == [5, 4, 3]  # the old season is kept, but not listed
    assert e.match(1)["phase"] == "done" and [m["id"] for m in e.match_graph()["matches"]] == [3, 4, 5]
    assert e.match(-test)["phase"] == "cancelled"
    assert e.match(1)["finished_at"] == 1797807822  # the file's times are UTC
    assert [q["name"] for q in e.queues()] == ["6Mans", "4Mans", "1s"]
    board = {r["id"]: r for r in e.leaderboard(1)}
    a = board[A]
    assert (a["name"], a["mmr"], a["wins"], a["losses"], a["streak"], a["best_streak"], a["peak"]) == ("Current name", 1030, 2, 1, -1, 2, 1160)
    assert e.user_view(p[2])["name"] == "P_0".replace("0", "2")
    view = e.match_view(e.match(5))
    assert not view["mvp_open"] and not view["rematch_open"] and view["winner"] == 1
    assert len(e.profile(A)["queues"][0]["graph"]) == 3
    e.set_result(5, 0, "1")  # results from the old bot can be corrected, and put back
    e.set_result(5, 1, "1")
    assert {r["id"]: r["mmr"] for r in e.leaderboard(1)} == {u: r["mmr"] for u, r in board.items()}
    with pytest.raises(QueueError):
        e.vote_mvp(5, A, B)

    for u in p:
        e.join(1, u)
    mid = e.active_match_of(A)["id"]
    assert mid == 6  # numbering carries on
    e.set_result(mid, 0, "1")
    e.set_result(mid, None, "1")
    assert {r["id"]: r["mmr"] for r in e.leaderboard(1)} == {u: r["mmr"] for u, r in board.items()}
    e.join(1, A)
    for u in p[1:]:
        e.join(1, u)
    e.set_result(e.active_match_of(A)["id"], 0, "1")
    with pytest.raises(SystemExit, match="already been played"):
        importer.main(args)
