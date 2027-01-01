import json
import random
from collections import Counter

import pytest

from inhouse.engine import TIE, Engine, QueueError, clean_config
from inhouse.rating import (OLD_RANKS, SIGMA_MIN, SIGMA_RESET, SIGMA_START, balance,
                            rank_for, update)


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def e():
    eng = Engine(clock=Clock(), rng=random.Random(1))
    for i in range(1, 21):
        eng.upsert_user(i, f"P{i}")
    return eng


def queue(e, **cfg):
    return e.create_queue("Test", {"team_size": 2, "best_of": 1, "start_mmr": 600, **cfg}, "1")


def fill(e, q, ids=(1, 2, 3, 4)):
    for i in ids:
        e.join(q, i)
    return e.active_match_of(ids[0])["id"]


def live(e, q, ids=(1, 2, 3, 4)):
    mid = fill(e, q, ids)
    for p in e.players(mid):  # includes party members who came along
        e.ready(mid, p["user_id"])
    return mid


def team(e, mid, t):
    return [p["user_id"] for p in e.players(mid) if p["team"] == t]


def win(e, mid, t):
    for p in e.players(mid):
        if e.match(mid)["phase"] == "live":
            e.vote(mid, p["user_id"], "winner", t)


def settled(*mmrs):
    return [(m, SIGMA_MIN) for m in mmrs]


def test_rating_shape():
    for size in (1, 2, 3):
        (win,), (loss,) = [{round(m) for m, _ in t} for t in update([settled(*[800] * size)] * 2, (1, 0))]
        assert (win, loss) == (809, 791)
    even = update([settled(800), settled(800)], (1, 0))[0][0][0] - 800
    upset = update([settled(700), settled(900)], (1, 0))[0][0][0] - 700
    expected = update([settled(900), settled(700)], (1, 0))[0][0][0] - 900
    assert upset > even > expected > 0
    new = update([[(600, SIGMA_START)], [(600, SIGMA_START)]], (1, 0))[0][0]
    assert round(new[0] - 600) == 30 > 3 * even and new[1] < SIGMA_START
    upset = update([[(300, SIGMA_START)], [(1200, SIGMA_START)]], (1, 0))
    assert (round(upset[0][0][0]), round(upset[1][0][0])) == (330, 1170)  # nobody moves by more than 30
    double = update([[(600, SIGMA_START)], [(600, SIGMA_START)]], (1, 0), 18)[0][0]
    assert round(double[0] - 600) == 60  # unless staff make a win worth more


def test_uncertainty_settles_in_50_to_100_games():
    sigma, games = SIGMA_START, 0
    while sigma > SIGMA_MIN:
        sigma = update([[(600, sigma)], [(600, sigma)]], (1, 0))[0][0][1]
        games += 1
    assert 30 <= games <= 100, games


def test_ratings_recover_true_skill():
    """Players whose real strength differs should end up ordered and spread out."""
    rng, sigma = random.Random(3), SIGMA_START
    truth = {i: 400 + 80 * i for i in range(12)}
    rated = {i: (600.0, sigma) for i in truth}
    for _ in range(1500):
        ids = rng.sample(list(truth), 6)
        one, two = balance({i: rated[i][0] for i in ids}, rng)
        gap = (sum(truth[i] for i in two) - sum(truth[i] for i in one)) / 3
        won = rng.random() < 1 / (1 + 10 ** (gap / 300))
        for team, new in zip((one, two), update([[rated[i] for i in t] for t in (one, two)], (won, not won))):
            rated.update(zip(team, new))
    low, high = [sum(rated[i][0] for i in r) / 4 for r in (range(4), range(8, 12))]
    assert high - low > 250


def test_ranks(e):
    name = lambda m, duel=False: rank_for(e.ranks(), m, duel)["name"]
    assert [name(m) for m in (-5, 899, 900, 970, 1000, 1025, 1050, 1099, 1100, 3000)] == \
        ["D", "D", "C", "B", "B", "A", "S", "S", "S+", "S+"]
    assert [name(m, True) for m in (499, 500, 600, 650, 700)] == ["D", "C", "B", "S", "S+"]


def test_new_players_start_in_the_middle_rank(e):
    for size, start in ((3, 1000), (1, 600)):
        q = e.create_queue(f"{size}s", {"team_size": size, "placements": 0}, "1")
        now = e.standing(q, 1)
        assert (now["mmr"], now["rank"]["name"]) == (start, "B")


def test_old_default_ranks_are_replaced_but_not_staff_ones(tmp_path):
    path = tmp_path / "old.db"
    names = [f"{n} {i}" for n in ("Bronze", "Silver", "Gold", "Platinum", "Diamond", "Champion", "Grand Champion")
             for i in ("I", "II", "III")] + ["Supersonic Legend"]
    old = [{"name": n, "min_mmr": m, "min_duel": d, "color": "#ffffff"} for n, (m, d) in zip(names, OLD_RANKS)]
    letters = ["D", "C", "B", "A", "S", "S+"]

    def reopened(ranks):
        first = Engine(path)
        first.set_ranks(ranks, "1")
        first.db.close()
        again = Engine(path)
        got = [r["name"] for r in again.ranks()]
        again.db.close()
        return got

    assert reopened(old) == letters
    assert reopened([{**old[0], "role_id": "7"}, *old[1:]]) == names
    assert reopened([old[0], {**old[1], "min_mmr": 180}, *old[2:]]) == names
    assert reopened([{"name": "Wood", "min_mmr": 0, "color": "#ffffff"}]) == ["Wood"]


def test_placements_then_soft_reset(e):
    q = queue(e, team_size=1, ready_seconds=0, placements=2)
    for _ in range(2):
        assert e.standing(q, 1)["rank"] is None
        win(e, fill(e, q, (1, 2)), 0)
    assert e.standing(q, 1)["rank"]
    mmr = e.mmr(q, 1)
    e._run("UPDATE ratings SET sigma=?", SIGMA_MIN)
    e.new_season(q, "1")
    assert e.rating(q, 1) == (mmr, SIGMA_RESET) and e.standing(q, 1)["placement"] == [0, 2]


def test_other_queue_only_raises_start(e):
    a, b = queue(e), queue(e)
    e.set_mmr(a, 1, 1200, "1")
    e.set_mmr(a, 2, 300, "1")
    assert e.mmr(b, 1) == 600
    e._run("UPDATE ratings SET wins=10")
    assert e.mmr(b, 1) == 1200 and e.mmr(b, 2) == 600


def test_balance():
    a, b = balance({"a": 1400, "b": 1300, "c": 1100, "d": 1000}, random.Random(0), 0)
    assert {frozenset(a), frozenset(b)} == {frozenset("ad"), frozenset("bc")}
    a, b = balance({"a": 1400, "b": 1300, "c": 1100, "d": 1000}, random.Random(0), 0, [("a", "b")])
    assert {frozenset(a), frozenset(b)} == {frozenset("ab"), frozenset("cd")}


def test_captains_take_turns_picking(e):
    mid = live(e, queue(e, team_size=4, team_mode="captains"), range(1, 9))
    sides = []
    while (m := e.match(mid))["phase"] == "draft":
        sides.append(json.loads(m["data"])["captains"].index(e.draft_turn(m)))
        e.pick(mid, e.draft_turn(m), next(p["user_id"] for p in e.players(mid) if p["team"] is None))
    first = sides[0]
    assert sides == [first, 1 - first] * 2 + [first]  # the last player has only one place to go
    assert len(team(e, mid, 0)) == len(team(e, mid, 1)) == 4


def test_full_match(e):
    q = queue(e)
    mid = live(e, q)
    assert e.match(mid)["phase"] == "live"
    winners, losers = team(e, mid, 0), team(e, mid, 1)
    assert len(winners) == len(losers) == 2
    e.vote(mid, 1, "winner", 0)
    e.vote(mid, 2, "winner", 0)
    assert e.match(mid)["phase"] == "live"  # 2 of 4 is not a majority
    e.vote(mid, 3, "winner", 0)
    assert e.match(mid)["phase"] == "done"
    assert all(e.mmr(q, u) > 620 for u in winners)
    assert all(e.mmr(q, u) < 580 for u in losers)
    assert [r["wins"] for r in e.leaderboard(q)] == [1, 1, 0, 0]
    e.join(q, 1)


def test_join_rules(e):
    q, q2 = queue(e), queue(e)
    e.join(q, 1)
    with pytest.raises(QueueError):
        e.join(q, 1)
    e.join(q2, 1)
    for i in (2, 3, 4):
        e.join(q, i)
    assert not e.entries(q2)  # popped elsewhere
    with pytest.raises(QueueError):
        e.join(q2, 1)


def test_ready_timeout_requeues_without_a_ban(e):
    q = queue(e)
    mid = fill(e, q)
    for i in (1, 2, 3):
        e.ready(mid, i)
    e.clock.now += 301
    e.tick()
    assert e.match(mid)["phase"] == "ready"  # held for a sub
    e.clock.now += 301
    e.tick()
    assert e.match(mid)["phase"] == "cancelled"
    assert [x["user_id"] for x in e.entries(q)] == ["1", "2", "3"]
    assert not e.bans() and e.dodges(4) == 1
    e.join(q, 4)  # a first dodge is only a warning
    assert e.active_match_of(4)


def dodge(e, q, uid):
    """uid lets one match go by; the other player is taken back out of the queue."""
    e.join(q, uid)
    e.join(q, 9)
    mid = e.active_match_of(uid)["id"]
    e.decline(mid, uid)
    if e.match(mid)["phase"] == "ready":
        e.set_result(mid, None, "1")  # rather than wait for a sub


def test_third_dodge_in_a_week_bans(e):
    q, seen = queue(e, team_size=1), []
    e.listeners.append(lambda kind, ident: kind == "dodge" and seen.append(ident.split(":")[1:4]))
    dodge(e, q, 1)
    dodge(e, q, 1)
    assert not e.bans()
    dodge(e, q, 1)
    assert [b["id"] for b in e.bans()] == ["1"]
    assert seen == [["1", "1", "3"], ["1", "2", "3"], ["1", "3", "3"]]
    e.clock.now += 3500
    with pytest.raises(QueueError, match="Dodged 3 matches in a week"):
        e.join(q, 1)
    e.clock.now += 101
    dodge(e, q, 1)  # the count started over
    assert not e.bans() and e.dodges(1) == 1


def test_old_dodges_expire_and_bans_can_be_off(e):
    q = queue(e, team_size=1)
    dodge(e, q, 1)
    dodge(e, q, 1)
    e.clock.now += 7 * 86400 + 1
    dodge(e, q, 1)
    assert not e.bans() and e.dodges(1) == 1
    off = queue(e, team_size=1, dodge_ban_seconds=0)
    for _ in range(4):
        dodge(e, off, 2)
    assert not e.bans() and e.dodges(2) == 0


def test_decline_uses_replacement(e):
    q = queue(e)
    mid = fill(e, q)
    e.ready(mid, 1)
    e.join(q, 5)
    e.decline(mid, 4)
    assert e.match(mid)["phase"] == "ready"
    assert {p["user_id"]: p["ready"] for p in e.players(mid)} == {"1": 1, "2": 0, "3": 0, "5": 0}
    assert not e.entries(q)


def test_captain_draft_and_timeout(e):
    q = queue(e, team_size=3, team_mode="captains")
    for i in range(1, 7):
        e.set_mmr(q, i, 1000 + i * 10, "1")
    mid = live(e, q, range(1, 7))
    m = e.match(mid)
    captains, first = json.loads(m["data"])["captains"], e.draft_turn(m)
    side = 1 - captains.index(first)
    second = captains[side]
    a, b, c, d = sorted({"1", "2", "3", "4", "5", "6"} - {first, second})  # lowest rated first
    assert m["phase"] == "draft"
    with pytest.raises(QueueError):
        e.pick(mid, second, a)
    e.pick(mid, first, c)
    assert e.draft_turn(e.match(mid)) == second
    with pytest.raises(QueueError):
        e.pick(mid, second, c)
    e.clock.now += 46
    e.tick()  # auto-picks the highest rated one left for the second captain
    assert d in team(e, mid, side)
    with pytest.raises(QueueError):
        e.pick(mid, second, a)  # nobody gets two picks in a row
    e.pick(mid, first, a)  # last player falls to the other team
    assert e.match(mid)["phase"] == "live"
    assert sorted(team(e, mid, side)) == sorted([b, d, second])


def test_captains_are_random_whatever_their_mmr(e):
    q, chosen, first = queue(e, team_size=3, team_mode="captains"), Counter(), Counter()
    for i in range(1, 7):
        e.set_mmr(q, i, 1000 + i * 100, "1")
    for _ in range(300):
        mid = live(e, q, range(1, 7))
        chosen.update(json.loads(e.match(mid)["data"])["captains"])
        first[e.draft_turn(e.match(mid))] += 1
        e.set_result(mid, None, "1")
    assert len(chosen) == len(first) == 6
    assert min(chosen.values()) > 60 and max(chosen.values()) < 140  # 100 each if it's fair
    assert min(first.values()) > 25 and max(first.values()) < 80  # 50 each
    make_party(e, 1, 2)
    for _ in range(60):  # friends stay together, so they never lead against each other
        mid = live(e, q, (1, 3, 4, 5, 6))
        assert set(json.loads(e.match(mid)["data"])["captains"]) != {"1", "2"}
        e.set_result(mid, None, "1")


def test_team_and_map_votes(e):
    q = queue(e, team_mode="vote", map_mode="vote", maps=["Ascent", "Bind"])
    mid = live(e, q)
    assert e.match(mid)["phase"] == "teamvote"
    for i in (1, 2, 3):
        e.vote(mid, i, "team", "random")
    assert e.match(mid)["phase"] == "mapvote"
    e.vote(mid, 1, "map", "Bind")
    e.clock.now += 46
    e.tick()
    assert (e.match(mid)["phase"], e.match(mid)["map"]) == ("live", "Bind")


def test_lobby_wait_then_winner_vote(e):
    q = queue(e, lobby_channel_id="5", best_of=3)
    mid = live(e, q)
    assert e.match(mid)["phase"] == "gather"
    with pytest.raises(QueueError):
        e.vote(mid, 1, "winner", "0")
    e.arrive(mid, [1, 2, 3, 99])
    assert e.match_view(e.match(mid))["here"] == ["1", "2", "3"]
    e.arrive(mid, [1, 2])  # someone stepped out again
    assert e.match(mid)["phase"] == "gather"
    e.clock.now += 20
    e.arrive(mid, [1, 2, 3, 4])
    assert e.match(mid)["phase"] == "live"
    began = e.clock.now  # play is timed from here, not from when the queue filled
    e.clock.now += 5
    assert e.match_view(e.match(mid))["live_at"] == began > e.match(mid)["created_at"]
    assert e.match_view(e.match(mid))["results"] == ["0", "1"]
    for bad in ("2", "tie", "2-0"):
        with pytest.raises(QueueError):
            e.vote(mid, 1, "winner", bad)
    for i in (1, 2, 3):
        e.vote(mid, i, "winner", "1")
    m = e.match_view(e.match(mid))
    assert (m["phase"], m["winner"]) == ("done", 1)


def test_lobby_wait_can_be_skipped_or_time_out(e):
    q = queue(e, lobby_channel_id="5")
    a, b = live(e, q), live(e, q, (5, 6, 7, 8))
    for i in (1, 2, 3):
        e.vote(a, i, "start", "yes")
    assert e.match(a)["phase"] == "live"
    e.clock.now += 601
    e.tick()
    assert e.match(b)["phase"] == "live"


def test_old_database_gets_new_settings(tmp_path):
    e = Engine(tmp_path / "x.db")
    q = e.create_queue("Q", {}, "1")
    e._run("UPDATE queues SET config='{\"team_size\": 4, \"dodge_ban_seconds\": 180}'")
    e.db.close()
    cfg = Engine(tmp_path / "x.db").queue_view(Engine(tmp_path / "x.db").queue(q))["config"]
    assert cfg["team_size"] == 4 and cfg["best_of"] == 3 and cfg["dodge_ban_seconds"] == 3600


def test_mvp(e):
    q = queue(e)
    mid = live(e, q)
    with pytest.raises(QueueError):
        e.vote_mvp(mid, 1, 2)  # not over yet
    win(e, mid, 0)
    for voter, target in ((1, 1), (9, 1), (1, 9)):
        with pytest.raises(QueueError):
            e.vote_mvp(mid, voter, target)
    e.vote_mvp(mid, 1, 2)
    assert e.mvp(mid) == "2" and e.profile(2)["queues"][0]["mvps"] == 1
    e.vote_mvp(mid, 2, 3)
    assert e.mvp(mid) is None  # tied
    e.vote_mvp(mid, 1, 3)
    assert e.mvp(mid) == "3"


def test_rematch(e):
    q = queue(e, team_mode="captains")
    mid = fill(e, q)
    for i in range(1, 5):
        e.ready(mid, i)
    while e.match(mid)["phase"] == "draft":
        e.clock.now += 46
        e.tick()
    win(e, mid, 0)
    for i in (1, 2, 3):
        e.vote_rematch(mid, i)
    again = e.active_match_of(1)["id"]
    assert e.match(again)["phase"] == "ready"
    with pytest.raises(QueueError, match="already on"):
        e.vote_rematch(mid, 4)
    for i in range(1, 5):
        e.ready(again, i)
    assert e.match(again)["phase"] == "live"  # no second draft
    assert team(e, again, 0) == team(e, mid, 0)
    win(e, again, 1)
    for i in (1, 2, 3):
        e.vote_rematch(again, i)
    e.decline(e.active_match_of(1)["id"], 4)
    assert not e.entries(q)  # nobody is queued who didn't ask to be
    assert not e.bans()  # turning down a rematch isn't dodging
    e.clock.now += 1801
    with pytest.raises(QueueError, match="too late"):
        e.vote_rematch(again, 1)


def test_vote_toggle_outsiders_and_cancel(e):
    q = queue(e)
    mid = live(e, q)
    with pytest.raises(QueueError):
        e.vote(mid, 9, "winner", 0)
    with pytest.raises(QueueError):
        e.vote(mid, 1, "winner", "tie")
    e.vote(mid, 1, "winner", 0)
    e.vote(mid, 1, "winner", 0)
    assert e.tally(mid, "winner") == {}
    for i in (1, 2, 3):
        e.vote(mid, i, "cancel", "yes")
    assert e.match(mid)["phase"] == "cancelled"
    assert e.mmr(q, 1) == 600


def test_staff_only_reporting(e):
    q = queue(e, report_mode="staff")
    mid = live(e, q)
    with pytest.raises(QueueError, match="staff"):
        e.vote(mid, 1, "winner", 0)
    e.set_result(mid, 1, "1")
    assert e.match(mid)["winner"] == 1


def test_correction_replays_later_matches(e):
    """Correcting a result must equal having scored it that way to begin with."""
    def play(first_winner, fix=None):
        eng = Engine(clock=Clock(), rng=random.Random(4))
        for i in range(1, 8):
            eng.upsert_user(i, f"P{i}")
        q = queue(eng)
        mids = []
        for n, ids in enumerate([(1, 2, 3, 4), (1, 2, 5, 6), (3, 4, 5, 7)]):
            eng.clock.now += 10
            mids.append(live(eng, q, ids))
            eng.rng = random.Random(n)
            win(eng, mids[-1], first_winner if n == 0 else 1)
        return eng, q, mids

    # Teams are fixed by hand so both runs play the same line-ups.
    wrong, q, mids = play(0)
    wrong.set_result(mids[0], 1, "1")
    state = {i: (600.0, SIGMA_START) for i in "1234567"}
    for mid in mids:
        teams = [team(wrong, mid, 0), team(wrong, mid, 1)]
        for t, new in zip(teams, update([[state[u] for u in t] for t in teams], (0, 1))):
            state.update(zip(t, new))
    for u, (mmr, sigma) in state.items():
        assert wrong.rating(q, u) == pytest.approx((mmr, sigma))
    assert sum(r["games"] for r in wrong.leaderboard(q)) == 12
    # Voiding the first leaves only the other two; it can then be scored again.
    wrong.set_result(mids[0], None, "1")
    assert sum(r["games"] for r in wrong.leaderboard(q)) == 8
    wrong.set_result(mids[0], TIE, "1")
    assert wrong.match(mids[0])["phase"] == "done"


def test_correction_keeps_manual_rating(e):
    q = queue(e)
    mid = live(e, q)
    win(e, mid, 0)
    e.set_mmr(q, 1, 900, "1")
    e.set_result(mid, 1, "1")
    assert e.mmr(q, 1) == 900


def test_floor(e):
    q = queue(e, start_mmr=10, mmr_floor=0)
    mid = live(e, q)
    win(e, mid, 0)
    assert all(e.mmr(q, u) == 0 for u in team(e, mid, 1))


def test_substitute(e):
    q = queue(e)
    mid = live(e, q)
    e.vote(mid, 1, "winner", 0)
    e.substitute(mid, 1, 7, "2")
    assert "7" in [p["user_id"] for p in e.players(mid)] and e.tally(mid, "winner") == {}
    with pytest.raises(QueueError):
        e.substitute(mid, 2, 7, "2")
    e.join(q, 1)


def test_most_votes_wins_when_voting_closes(e):
    q = queue(e, team_mode="random")
    mid = live(e, q)
    e.clock.now += 1200
    e.vote(mid, 1, "winner", 1)
    view = e.match_view(e.match(mid))
    assert view["voting"] and view["deadline"] == e.clock.now + 300
    e.clock.now += 200
    e.vote(mid, 2, "winner", 1)  # the window doesn't restart
    e.vote(mid, 3, "winner", 0)
    e.tick()
    assert e.match(mid)["phase"] == "live"
    e.clock.now += 101
    e.tick()
    view = e.match_view(e.match(mid))
    assert (view["phase"], view["winner"], view["voting"]) == ("done", 1, False)


def test_no_votes_or_a_tie_needs_staff(e):
    q = queue(e, team_mode="random")
    none, tied = live(e, q), live(e, q, (5, 6, 7, 8))
    for i, side in ((5, 0), (6, 0), (7, 1), (8, 1)):
        e.vote(tied, i, "winner", side)
    assert e.match_view(e.match(tied))["staff_needed"] == "tie"  # everyone voted, so no need to wait
    e.clock.now += 3601
    e.tick()
    view = e.match_view(e.match(none))
    assert (view["phase"], view["staff_needed"], view["deadline"]) == ("live", "none", None)
    e.clock.now += 99999
    e.tick()
    assert e.match(none)["phase"] == e.match(tied)["phase"] == "live"
    e.vote(none, 1, "winner", 0)  # one late vote doesn't reopen the window or decide it
    assert e.match_view(e.match(none))["staff_needed"] == "none" and e.match(none)["deadline"] is None
    e.settle(none, 1, "1")
    assert e.match(none)["winner"] == 1 and not e.match_view(e.match(none))["staff_needed"]
    with pytest.raises(QueueError, match="already settled"):
        e.settle(none, 0, "1")
    e.vote(tied, 7, "winner", 0)  # someone changes their mind
    assert e.match(tied)["winner"] == 0


def test_players_are_asked_if_they_still_want_to_queue(e):
    q = queue(e)
    here = lambda: [x["user_id"] for x in e.entries(q)]
    e.join(q, 1), e.join(q, 2), e.join(q, 3)
    e.clock.now += 3599
    e.tick()
    assert not e.still_check(q)
    e.clock.now += 1
    e.tick()
    assert e.still_check(q) == {"until": e.clock.now + 600, "waiting": ["1", "2", "3"]} and here() == ["1", "2", "3"]
    e.stay(q, 2), e.stay(q, 2)  # pressing it twice is fine
    e.leave(q, 3), e.join(q, 3)  # so is coming back
    assert e.still_check(q)["waiting"] == ["1"]
    e.clock.now += 599
    e.tick()
    assert "1" in here()
    e.clock.now += 1
    e.tick()
    assert here() == ["2", "3"] and not e.still_check(q)
    assert e.queue_view(e.queue(q))["resets_at"] == e.clock.now + 3600  # a new hour
    with pytest.raises(QueueError, match="not in this queue any more"):
        e.stay(q, 1)
    e.clock.now += 3600
    e.tick()
    e.clock.now += 60
    e.stay(q, 2), e.stay(q, 3)  # everyone answered, so the hour starts now
    assert not e.still_check(q) and e.queue_view(e.queue(q))["resets_at"] == e.clock.now + 3600
    e.clock.now += 3600
    e.tick()
    e.join(q, 4), e.join(q, 5)  # the match takes them all, and the check ends with it
    e.tick()
    assert not here() and not e.still_check(q)


def test_queue_reset_season_and_archive(e):
    q = queue(e)
    e.join(q, 1)
    e.clock.now += 3601
    e.tick()
    assert [x["user_id"] for x in e.entries(q)] == ["1"]  # asked first
    e.clock.now += 601
    e.tick()
    assert not e.entries(q) and not e.still_check(q)
    mid = live(e, q)
    with pytest.raises(QueueError):
        e.new_season(q, "1")
    win(e, mid, 0)
    e.new_season(q, "1")
    assert e.leaderboard(q) == [] and len(e.leaderboard(q, 1)) == 4 and e.mmr(q, 1) != 600
    e.archive_queue(q, "1")
    assert e.queues() == [] and e.history()  # history survives


def test_one_v_one_and_no_ready(e):
    q = queue(e, team_size=1, ready_seconds=0, team_mode="captains")
    mid = fill(e, q, (1, 2))
    assert e.match(mid)["phase"] == "live" and len(team(e, mid, 0)) == 1


def test_shrinking_queue_pops(e):
    q = queue(e)
    e.join(q, 1)
    e.join(q, 2)
    e.update_queue(q, "1", config={"team_size": 1})
    assert e.active_match_of(1)


def test_config_validation():
    for bad in ({"team_size": 0}, {"team_size": "x"}, {"nope": 1}, {"map_mode": "vote"},
                {"team_mode": "?"}, {"allow_tie": "yes"}, {"best_of": 2}):
        with pytest.raises(QueueError):
            clean_config(bad)


def test_failed_action_rolls_back_without_events(e):
    q, seen = queue(e), []
    e.listeners.append(lambda *a: seen.append(a))
    with pytest.raises(QueueError):
        e.join(q, 999)
    assert seen == [] and not e.entries(q)


def test_views_serialise(e):
    q = queue(e)
    mid = live(e, q)
    win(e, mid, 0)
    json.dumps([e.match_view(e.match(mid)), e.queue_view(e.queue(q)), e.profile(1), e.audit_log()])


@pytest.mark.parametrize("size", range(1, 9))
def test_every_team_size_and_mode(size):
    for mode in ("balanced", "random", "captains"):
        eng = Engine(clock=Clock(), rng=random.Random(size))
        ids = list(range(size * 2))
        for i in ids:
            eng.upsert_user(i, str(i))
        q = eng.create_queue("q", {"team_size": size, "team_mode": mode}, "0")
        mid = live(eng, q, ids)
        while eng.match(mid)["phase"] == "draft":
            eng.clock.now += 46
            eng.tick()
        assert len(team(eng, mid, 0)) == len(team(eng, mid, 1)) == size


def test_mmr_and_team_votes(e):
    q = queue(e, team_mode="vote", mmr_mode="vote")
    mid = live(e, q)
    with pytest.raises(QueueError):
        e.vote(mid, 1, "team", "balanced")
    with pytest.raises(QueueError):
        e.vote(mid, 1, "mmr", "on")  # it already is
    for i in (1, 2, 3):
        e.vote(mid, i, "team", "captains")
    assert e.match(mid)["phase"] == "draft" and e.match_view(e.match(mid))["ranked"]  # nobody had to vote on MMR


def test_disabling_mmr_needs_a_majority_and_waits_for_it(e):
    q = queue(e, team_mode="vote", mmr_mode="vote")

    def ask(*who):
        mid = live(e, q)
        for i in who:
            e.vote(mid, i, "mmr", "off")
        for i in (1, 2, 3):
            e.vote(mid, i, "team", "captains")
        return mid
    mid = ask(1, 2)
    assert e.match(mid)["phase"] == "teamvote"  # someone asked, so the rest get a chance
    e.vote(mid, 4, "mmr", "off")
    assert e.match(mid)["phase"] == "draft" and not e.match_view(e.match(mid))["ranked"]
    e.set_result(mid, None, "1")
    mid = ask(1, 2)
    e.clock.now += 46
    e.tick()
    assert e.match(mid)["phase"] == "draft" and e.match_view(e.match(mid))["ranked"]  # half isn't enough
    e.set_result(mid, None, "1")
    mid = ask(1)
    e.vote(mid, 1, "mmr", "off")  # taking it back ends the wait
    assert e.match(mid)["phase"] == "draft" and e.match_view(e.match(mid))["ranked"]
    e.set_result(mid, None, "1")
    e.update_queue(q, "1", config={"team_mode": "random"})
    assert e.match(live(e, q))["phase"] == "live"  # never a vote just for MMR


def test_no_votes_means_mmr_on_with_captains(e):
    mid = live(e, queue(e, team_mode="vote", mmr_mode="vote"))
    e.clock.now += 46
    e.tick()
    assert e.match(mid)["phase"] == "draft" and e.match_view(e.match(mid))["ranked"]


def test_match_without_mmr_leaves_no_trace_on_ratings(e):
    q = queue(e, team_mode="vote", mmr_mode="vote")

    def play(choice, winner=0):
        mid = live(e, q)
        for i in (1, 2, 3) if choice == "off" else ():
            e.vote(mid, i, "mmr", "off")
        for i in (1, 2, 3):
            e.vote(mid, i, "team", "random")
        win(e, mid, winner)
        e.clock.now += 10
        assert e.match(mid)["phase"] == "done"
        return mid

    board = lambda: [(p["id"], p["mmr"], p["wins"], p["losses"], p["streak"], p["peak"]) for p in e.leaderboard(q)]
    casual = play("off")
    assert board() == []
    first = play("on")
    after_first = board()
    casual_2 = play("off", 1)
    assert board() == after_first
    view = e.match_view(e.match(casual_2))
    assert not view["ranked"] and all(p["delta"] is None for p in view["players"])
    e.profile(1)
    # Corrections on either side skip it.
    e.set_result(casual, 1, "1")
    e.set_result(casual_2, None, "1")
    assert e.match(casual)["winner"] == 1 and e.match(casual_2)["phase"] == "cancelled" and board() == after_first
    e.set_result(first, 1, "1")
    e.set_result(first, 0, "1")
    assert sorted(board()) == sorted(after_first)
    # A rematch keeps the choice and doesn't ask again.
    for i in (1, 2, 3):
        e.vote_rematch(casual, i)
    again = e.active_match_of(1)["id"]
    for i in (1, 2, 3, 4):
        e.ready(again, i)
    assert e.match(again)["phase"] == "live"
    win(e, again, 0)
    assert sorted(board()) == sorted(after_first)


def test_mmr_off_survives_a_draft_and_can_be_fixed_by_staff(e):
    q = queue(e, team_mode="captains", mmr_mode="off")
    mid = live(e, q)
    while e.match(mid)["phase"] == "draft":
        turn = e.draft_turn(e.match(mid))
        e.pick(mid, turn, next(p["user_id"] for p in e.players(mid) if p["team"] is None))
    e.set_result(mid, 0, "1")
    assert not e.match_view(e.match(mid))["ranked"] and e.leaderboard(q) == []
    e.update_queue(q, "1", config={"mmr_mode": "on"})
    with pytest.raises(QueueError):
        e.update_queue(q, "1", config={"mmr_mode": "maybe"})


def test_leaderboard_past_day(e):
    q = queue(e, team_mode="random")
    old = live(e, q)
    win(e, old, 0)
    e.clock.now += 86400 - 60  # just inside the window
    assert all(len(p["day"]["points"]) == 1 for p in e.leaderboard(q))
    e.clock.now += 120  # now it isn't
    assert all(p["day"] == {"start": p["mmr"], "change": 0, "points": []} for p in e.leaderboard(q))
    before = {p["id"]: p["mmr"] for p in e.leaderboard(q)}
    for _ in range(2):
        win(e, live(e, q), 0)
        e.clock.now += 60
    casual = live(e, queue(e, team_mode="random", mmr_mode="off"))
    win(e, casual, 0)
    for p in e.leaderboard(q):
        day = p["day"]
        assert day["start"] == before[p["id"]] and len(day["points"]) == 2
        assert sum(point[2] for point in day["points"]) == day["change"]
        assert day["points"][-1][1] == p["mmr"] and day["change"] == p["mmr"] - day["start"]


def make_party(e, *uids):
    for u in uids[1:]:
        e.invite(uids[0], u)
        e.accept(uids[0], u)


def test_party_rules(e):
    e.invite(1, 2)
    with pytest.raises(QueueError):
        e.accept(1, 3)  # not invited
    e.accept(1, 2)
    with pytest.raises(QueueError):
        e.accept(1, 2)  # used up
    e.invite(1, 3)
    e.clock.now += 601
    with pytest.raises(QueueError):
        e.accept(1, 3)  # too late
    make_party(e, 5, 6)
    make_party(e, 1, 5)  # moves over, which ends the other party
    assert e.party(1) == ["1", "2", "5"] and e.party(6) == ["6"]
    e.leave_party(1)
    make_party(e, 1, 7)  # a fresh party, not the old one
    assert e.party(1) == ["1", "7"] and e.party(2) == ["2", "5"]
    e.clock.now += 6 * 3600 + 1
    assert e.party(1) == ["1"]
    make_party(e, 1, 2)
    assert e.party(1) == ["1", "2"] and e.party(5) == ["5"]


def test_party_queues_together(e):
    make_party(e, 1, 2)
    q, solo = queue(e), queue(e, team_size=1)
    assert e.join(solo, 1) == ["1"]
    assert e.join(q, 2) == ["2", "1"]
    e.leave(q, 1)
    e.join(q, 3)
    e.join(q, 4)
    e.leave(q, 2)
    e.join(q, 5)
    with pytest.raises(QueueError, match="spot"):
        e.join(q, 1)
    e.leave(q, 5)
    e.ban(2, 60, "x", "1")
    with pytest.raises(QueueError, match="P2"):
        e.join(q, 1)
    assert [x["user_id"] for x in e.entries(q)] == ["3", "4"]
    make_party(e, 6, 7, 8)
    with pytest.raises(QueueError, match="too big"):
        e.join(q, 6)


@pytest.mark.parametrize("mode", ["random", "balanced", "captains"])
@pytest.mark.parametrize("seed", range(6))
def test_parties_share_a_team(e, mode, seed):
    e.rng.seed(seed)
    q = queue(e, team_size=3, team_mode=mode)
    for i in range(1, 7):
        e.set_mmr(q, i, 1000 + e.rng.randrange(500), "1")
    make_party(e, 1, 2)
    make_party(e, 3, 4)
    mid = live(e, q, (1, 3, 5, 6))
    while (m := e.match(mid))["phase"] == "draft":
        free = [p["user_id"] for p in e.players(mid) if p["team"] is None]
        e.pick(mid, e.draft_turn(m), e.rng.choice(free))
    side = {p["user_id"]: p["team"] for p in e.players(mid)}
    assert m["phase"] == "live" and sorted(side.values()) == [0, 0, 0, 1, 1, 1]
    if mode != "captains":  # a captain can pick a lone player and leave no room for a pair
        assert side["1"] == side["2"] and side["3"] == side["4"]


def test_two_pairs_skip_the_draft(e):
    q = queue(e, team_mode="captains")
    make_party(e, 1, 2)
    make_party(e, 3, 4)
    mid = live(e, q, (1, 3))
    assert e.match(mid)["phase"] == "live"
    assert {frozenset(team(e, mid, 0)), frozenset(team(e, mid, 1))} == {frozenset("12"), frozenset("34")}


def test_locking_and_staff_queue_tools(e):
    q = queue(e)
    e.join(q, 1)
    e.set_locked(q, True, "1")
    with pytest.raises(QueueError, match="locked"):
        e.join(q, 2)
    e.add_player(q, 2, "1")
    e.kick(q, 1, "1")
    with pytest.raises(QueueError):
        e.kick(q, 1, "1")
    assert [x["user_id"] for x in e.entries(q)] == ["2"]
    e.set_locked(q, False, "1")
    with pytest.raises(QueueError, match="exactly 4"):
        e.start_with(q, [2, 3, 4], "1")
    mid = e.start_with(q, [2, 3, 4, 5], "1")
    assert e.match(mid)["phase"] == "ready" and not e.entries(q)


def test_activity(e):
    q = queue(e, team_mode="random")
    win(e, live(e, q), 0)
    a = e.activity()
    assert len(a["matches"]) == 1 and a["players"] == 4 and len(a["queues"][0]["players"]) == 4
    e.clock.now += 31 * 86400
    assert e.activity()["matches"] == []


def test_force_moves_every_step(e):
    q = queue(e, team_mode="vote", mmr_mode="vote", map_mode="vote", maps=["A", "B"], lobby_channel_id="5")
    mid, seen = fill(e, q), []
    while (phase := e.match(mid)["phase"]) != "live":
        seen.append(phase)
        e.force(mid, "1")
    assert seen == ["ready", "teamvote", "draft", "mapvote", "gather"]
    with pytest.raises(QueueError):
        e.force(mid, "1")
    lobby = json.loads(e.match(mid)["data"])["lobby"]
    assert lobby["name"] == f"match{mid}" and len(lobby["password"]) == 4
    assert lobby["password"] not in str(e.match_view(e.match(mid)))  # the portal never sees it


def test_player_page_numbers(e):
    q = queue(e, team_mode="random")
    for _ in range(3):
        mid = live(e, q)
        win(e, mid, 0)
        e.clock.now += 60
    e.set_ign(1, "  Big   Boost ")
    p = e.profile(1)
    (mine,) = p["queues"]
    assert p["ign"] == "Big Boost" and mine["position"] in (1, 2, 3, 4)
    assert sum(g["won"] > 0 for g in mine["graph"]) == mine["wins"]
    assert sum(m["with"]["games"] for m in mine["matchups"]) == 3
    assert sum(m["vs"]["games"] for m in mine["matchups"]) == 6
    assert sum(m["with"]["wins"] for m in mine["matchups"]) == mine["wins"]
    assert all(m["vs"]["wins"] + m["vs"]["losses"] == m["vs"]["games"] for m in mine["matchups"])
    assert e.match_view(e.match(mid))["players"][0]["ign"] == "Big Boost"


@pytest.mark.parametrize("mode", ["captains", "random", "balanced"])
def test_colours_are_random(e, mode):
    q, seen = queue(e, team_mode=mode), set()
    for uid, mmr in ((1, 1500), (2, 1400), (3, 1000), (4, 900)):
        e.set_mmr(q, uid, mmr, "1")
    for _ in range(30):
        mid = live(e, q)
        if mode == "captains":
            seen.add(json.loads(e.match(mid)["data"])["captains"].index(e.draft_turn(e.match(mid))))
        else:
            seen.add(next(p["team"] for p in e.players(mid) if p["user_id"] == "1"))
        e.set_result(mid, None, "1")
    assert seen == {0, 1}


def test_next_in_line_replaces_a_dodger(e):
    q = queue(e, team_size=2)
    for u in (1, 2, 3, 4):
        e.join(q, u)
    mid = e.active_match_of(1)["id"]
    e.ready(mid, 1)
    for u, mmr in ((7, 100), (6, 600), (5, 601)):  # 7 has waited longest, though 6 is the closest match
        e.set_mmr(q, u, mmr, "1")
        e.join(q, u)
    e.decline(mid, 4)
    assert set(e._ids(mid)) == {"1", "2", "3", "7"} and [x["user_id"] for x in e.entries(q)] == ["6", "5"]
    assert {p["user_id"]: p["ready"] for p in e.players(mid)} == {"1": 1, "2": 0, "3": 0, "7": 0}
    e._fail_ready(e.match(mid), ["2", "3"])  # two at once keep the order too
    assert set(e._ids(mid)) == {"1", "7", "6", "5"} and not e.entries(q)


def held(e):
    """A 2v2 where player 4 declined with nobody waiting."""
    q = queue(e, team_size=2)
    for u in (1, 2, 3, 4):
        e.join(q, u)
    mid = e.active_match_of(1)["id"]
    e.ready(mid, 1)
    e.decline(mid, 4)
    return q, mid


def test_match_waits_for_a_sub(e):
    q, mid = held(e)
    assert e.match(mid)["phase"] == "ready" and e.match_view(e.match(mid))["open"] == 1
    assert e.match(mid)["deadline"] == e.clock.now + 300 and not e.active_match_of(4) and e.dodges(4) == 1
    e.ready(mid, 2)
    e.ready(mid, 3)
    assert e.match(mid)["phase"] == "ready"  # still a player short
    with pytest.raises(QueueError, match="short a player"):
        e.force(mid, "1")
    e.clock.now += 290
    e.join(q, 5)
    assert e.active_match_of(5)["id"] == mid and not e.entries(q)
    assert e.match(mid)["deadline"] == e.clock.now + json.loads(e.match(mid)["config"])["ready_seconds"]
    e.ready(mid, 5)
    assert e.match(mid)["phase"] != "ready" and len(e._ids(mid)) == 4


def test_no_sub_in_time_calls_it_off(e):
    q, mid = held(e)
    e.ready(mid, 2)
    e.clock.now += 301
    e.tick()
    assert e.match(mid)["phase"] == "cancelled" and set(e._ids(mid)) == {"1", "2", "3", "4"}
    assert [x["user_id"] for x in e.entries(q)] == ["1", "2"]  # 3 never pressed Ready
    assert e.dodges(3) == 0


def test_second_dodge_while_waiting_and_locked_queue(e):
    q, mid = held(e)
    e.clock.now += 100
    e.decline(mid, 3)
    assert e.match_view(e.match(mid))["open"] == 2 and e.match(mid)["deadline"] == e.clock.now + 300
    e.join(q, 5)
    assert e.match_view(e.match(mid))["open"] == 1
    e.join(q, 4)  # whoever dodged may come back for the spot
    assert set(e._ids(mid)) == {"1", "2", "4", "5"} and e.match_view(e.match(mid))["open"] == 0
    e.set_locked(q, True, "1")
    e.decline(mid, 5)
    assert e.match(mid)["phase"] == "cancelled" and len(e.entries(q)) == 3


def test_accidental_dodger_takes_their_spot_back(e):
    q, mid = held(e)
    slot = json.loads(e.match(mid)["data"])["open"][0]["slot"]
    e.clock.now += 299
    assert e.join(q, 4) == ["4"] and e.active_match_of(4)["id"] == mid
    assert e.dodges(4) == 0 and not e.entries(q)
    assert {p["user_id"]: p["slot"] for p in e.players(mid)}["4"] == slot and e.match_view(e.match(mid))["open"] == 0
    assert e.match(mid)["deadline"] == e.clock.now + json.loads(e.match(mid)["config"])["ready_seconds"]
    e.decline(mid, 4)  # only once per match, so nobody can hold everyone up
    assert not e.spot_kept(e.match(mid), 4) and e.dodges(4) == 1
    e.join(q, 4)  # still welcome as a sub, but the dodge stays
    assert e.active_match_of(4)["id"] == mid and e.dodges(4) == 1


def test_coming_back_lifts_the_ban_that_dodge_caused(e):
    q = queue(e, team_size=1)
    dodge(e, q, 1)
    dodge(e, q, 1)
    for again in (True, False):
        for u in (1, 2):
            e.join(q, u)
        mid = e.active_match_of(1)["id"]
        e.decline(mid, 1)
        assert e.bans() and e.dodges(1) == 0
        if again:
            e.join(q, 1)
            assert not e.bans() and e.dodges(1) == 2 and e.active_match_of(1)["id"] == mid
            e.set_result(mid, None, "1")
    e.ban(1, 86400, "Staff said so", "2")  # a ban from staff since then stands
    with pytest.raises(QueueError, match="Staff said so"):
        e.join(q, 1)
    assert e.bans() and not e.active_match_of(1)


def test_a_taken_spot_is_gone(e):
    q, mid = held(e)
    e.join(q, 5)
    assert e.join(q, 4) == ["4"] and not e.active_match_of(4) and e.dodges(4) == 1
    assert [x["user_id"] for x in e.entries(q)] == ["4"]


def test_sigma_is_shown_in_mmr(e):
    q = queue(e)
    mid = live(e, q)
    assert e.match_view(e.match(mid))["sigma"] is None  # nothing to show until it's over
    e.set_result(mid, 0, "1")
    view = e.match_view(e.match(mid))
    assert view["sigma"] == 167 and {p["sigma"] for p in view["players"]} == {167}  # from before the match
    assert all(50 <= p["sigma"] < 167 for p in e.leaderboard(q))
    assert e.profile("1")["queues"][0]["sigma"] == next(p["sigma"] for p in e.leaderboard(q) if p["id"] == "1")


def test_calculator_moves_newer_players_further():
    e = Engine()
    q = e.create_queue("Q", {"team_size": 3}, "1", "c1")
    even = lambda games: e.calculate(q, "1000,1000,1000", "1000,1000,1000", games)["outcomes"][0][1][0][0][1]
    assert (even(0), even(10), even(100)) == (30, 28, 9)
    assert e.calculate(q, "1000", "1000") == e.calculate(q, "1000", "1000", 100) and even(-5) == 30


def test_the_staff_log_says_who_did_it():
    e = Engine()
    e.upsert_user(1, "Mayor")
    for actor in ("1", "2", "system", "import", "setup"):
        e.audit(actor, "did it")
    assert [a["actor"] for a in e.audit_log()] == ["Claude", "Claude", "The bot", "Unknown", "Mayor"]
