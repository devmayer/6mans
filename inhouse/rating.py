"""Rocket League style ratings and team balancing. Pure functions, no state.

Psyonix hasn't published its formula. It has described the approach: a hidden
skill estimate plus an uncertainty that shrinks as you play. This follows that
shape using a standard Bayesian update (Weng & Lin's Bradley-Terry model):

* skill starts at 25 and uncertainty at 25/3, never dropping below 2.5
* shown MMR = skill * 20 + 100, so a new player starts at 600
* beating a better team pays more, losing to a worse one costs more
* new players swing a lot, settled players about 9 points for an even match,
  and nobody moves more than 30 (our own limit)

The 20x+100 scale and the 9 points are community figures, not official ones.
"""
from itertools import combinations
from math import exp, sqrt

SIGMA_START = 25 / 3
SIGMA_MIN = 2.5
SIGMA_RESET = 4.0  # uncertainty is raised to at least this at a new season
SCALE = 20
BETA = 25 / 6  # how much one match's result can be luck
MOST = 30 / 9  # the biggest change one match can make, in even wins: 30 points unless staff change what a win is worth
TYPICAL_WIN = SCALE * SIGMA_MIN ** 2 / sqrt(2 * SIGMA_MIN ** 2 + 2 * BETA ** 2) / 2


def team_skill(ratings: list[float], top_weight: float) -> float:
    """Average rating, pulled towards the best player by top_weight (0 to 1)."""
    return (1 - top_weight) * sum(ratings) / len(ratings) + top_weight * max(ratings)


def _odds(teams, top_weight, variance):
    """(how unsure the match is, the first team's chance to win) for two lists of (mmr, sigma)."""
    skill = [team_skill([mmr for mmr, _ in t], top_weight) for t in teams]
    c = sqrt(sum(sum(s * s for _, s in t) / len(t) for t in teams) + 2 * BETA ** 2)
    if variance:
        return c, 1 / (1 + 10 ** max(-300.0, min(300.0, (skill[1] - skill[0]) / variance)))
    return c, 1 / (1 + exp(max(-500.0, min(500.0, (skill[1] - skill[0]) / SCALE / c))))


def win_chance(teams, top_weight=0.25, variance=0) -> float:
    """The first team's chance to win, which is what MMR changes are worked out from."""
    return _odds(teams, top_weight, variance)[1]


def update(teams, scores, even_win=9.0, top_weight=0.25, variance=0, static=False):
    """teams is two lists of (mmr, sigma); scores is 1/0/0.5 for each team.

    Returns the same shape with new values. even_win is what a settled player
    gets for winning an even match.

    variance is how much an MMR gap matters: lower means the favourite gains less and an upset pays more. 0 works it
    out from how sure we are of everyone, like Rocket League. static moves everyone by exactly even_win.
    Without static, nobody moves by more than MOST even wins.
    """
    if static:
        return [[(mmr + even_win * (2 * score - 1), max(SIGMA_MIN, s * 0.95)) for mmr, s in team]
                for team, score in zip(teams, scores)]
    c, p = _odds(teams, top_weight, variance)
    result, most = [], MOST * even_win
    for team, score, win_chance in zip(teams, scores, (p, 1 - p)):
        result.append([(mmr + max(-most, min(most, SCALE * s * s / c * (score - win_chance) * even_win / TYPICAL_WIN)),
                        max(SIGMA_MIN, s * sqrt(1 - s * s / (c * c) * p * (1 - p))))
                       for mmr, s in team])
    return result


def settled(games: int) -> float:
    """Uncertainty left after this many even matches."""
    sigma = SIGMA_START
    for _ in range(min(games, 200)):
        sigma = update([[(0, sigma)], [(0, sigma)]], [1, 0])[0][0][1]
    return sigma


def _split_up(team: list[str], parties) -> int:
    """How many parties this team would break apart."""
    return sum(0 < sum(u in team for u in party) < len(party) for party in parties)


def shuffle_teams(players: list[str], rng, parties=()) -> tuple[list[str], list[str]]:
    """Random equal teams, keeping parties together wherever they fit."""
    players = list(players)
    rng.shuffle(players)
    half = len(players) // 2
    if parties:
        options = list(combinations(players, half))
        fewest = min(_split_up(o, parties) for o in options)
        one = list(rng.choice([o for o in options if _split_up(o, parties) == fewest]))
        return one, [p for p in players if p not in one]
    return players[:half], players[half:]


def balance(ratings: dict[str, float], rng, top_weight=0.25, parties=()) -> tuple[list[str], list[str]]:
    """Split players into two equal teams with the closest team skill, keeping parties together."""
    players = list(ratings)
    rng.shuffle(players)  # so equally good splits don't always repeat
    anchor, rest = players[0], players[1:]
    best, best_gap = None, None
    for combo in combinations(rest, len(players) // 2 - 1):
        one = [anchor, *combo]
        two = [p for p in players if p not in one]
        gap = (_split_up(one, parties), abs(team_skill([ratings[p] for p in one], top_weight)
                                            - team_skill([ratings[p] for p in two], top_weight)))
        if best_gap is None or gap < best_gap:
            best, best_gap = (one, two), gap
    return best if rng.random() < 0.5 else best[::-1]


# (name, from MMR, from MMR in 1v1, colour). Most players sit between B and A: everyone starts at 1000, or 600 in 1v1.
DEFAULT_RANKS = [("D", 0, 0, "#949bb0"), ("C", 900, 500, "#39d98a"), ("B", 970, 570, "#4db2ff"),
                 ("A", 1025, 625, "#b08cff"), ("S", 1050, 650, "#ffb52e"), ("S+", 1100, 700, "#ff6474")]
ICONS = {"D": "d", "C": "c", "B": "b", "A": "a", "S": "s", "S+": "splus"}
# Where Rocket League's 22 ranks started, which were the default before. Lets old databases be recognised.
OLD_RANKS = list(zip(
    [0, 175, 220, 280, 340, 400, 460, 520, 580, 640, 715, 760, 835, 915, 980, 1075, 1195, 1315, 1435, 1575, 1707, 1868],
    [0, 154, 215, 275, 335, 395, 455, 515, 575, 635, 695, 755, 815, 875, 935, 995, 1048, 1115, 1167, 1224, 1287, 1342]))


def rank_icon(name):
    """The picture for a rank. None for one staff have named themselves."""
    return ICONS.get(name.strip().upper())


def rank_for(ranks: list[dict], mmr: float, duel: bool) -> dict | None:
    """The rank this MMR falls in. Anything below the first one counts as the first."""
    if not ranks:
        return None
    key = "min_duel" if duel else "min_mmr"
    ranks = sorted(ranks, key=lambda r: r[key])
    i = max((i for i, r in enumerate(ranks) if mmr >= r[key]), default=0)
    return {"name": ranks[i]["name"], "color": ranks[i]["color"], "role_id": ranks[i]["role_id"],
            "icon": rank_icon(ranks[i]["name"]), "level": i}
