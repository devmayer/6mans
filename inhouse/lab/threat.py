"""How close each moment is to a goal: the chance that a team scores in the next five seconds."""
import json
import math
from pathlib import Path

AHEAD = 5  # seconds
# A small network trained on this library. On games it had not seen, its percentages came true as often as they said (see README).
MODEL = json.loads((Path(__file__).resolve().parent / "threat_model.json").read_text())


def features(ball, vel, ours, theirs):
    """Seen from the attacking team, whose target goal is at +y. Cars are (x, y, z, vx, vy, vz, boost 0-255)."""
    x, y, z = ball
    gy = max(60.0, 5120 - y)
    dist = math.hypot(x, gy)
    wide = abs(math.atan2(893 - x, gy) - math.atan2(-893 - x, gy))
    toward = (-x * vel[0] + gy * vel[1]) / dist
    # Where the ball crosses the goal line if nobody touches it.
    t = gy / vel[1] if vel[1] > 200 else 9.0
    cx, cz = x + vel[0] * t, z + vel[2] * t - 325 * t * t
    if cz < 93:
        cz = 93
    target = 1.0 if t < 2.5 and abs(cx) < 850 and cz < 620 else 0.0
    d = lambda c: math.dist(c[:3], ball)
    a = min(ours, key=d, default=None)
    b = min(theirs, key=d, default=None)
    da, db = (d(a) if a else 6000.0), (d(b) if b else 6000.0)
    back = [c for c in theirs if c[1] > y]  # defenders between the ball and their goal
    keeper = min((math.hypot(c[0], 5120 - c[1]) for c in theirs), default=6000.0)
    behind = 1.0 if a and a[1] < y else 0.0
    speed = (a[3] * (x - a[0]) + a[4] * (y - a[1])) / (da or 1) if a else 0.0
    near = math.exp(-dist / 1600)
    return [near, math.exp(-dist / 4000), wide, toward / 2000, near * toward / 2000, target, target * max(0.0, 1 - t / 2.5), z / 1000, near * z / 1000,
            min(da, 4000) / 2000, min(db, 4000) / 2000, near * (min(db, 4000) - min(da, 4000)) / 2000, math.exp(-dist / 4000) * (min(db, 4000) - min(da, 4000)) / 2000,
            float(len(back) == 0), min(len(back), 3) / 3, near * float(len(back) == 0), min(keeper, 5000) / 2500, near * min(keeper, 5000) / 2500,
            behind, near * behind * max(0.0, speed) / 2000, (a[6] if a else 0) / 255, near * (a[6] if a else 0) / 255, (len(ours) - len(theirs)) / 2] + _shape(ball, near, math.exp(-dist / 4000), ours, theirs)


def _shape(ball, near, mid, ours, theirs):
    """Everyone's momentum, boost and distance to the net, and how the defenders are spread out."""
    x, y, _ = ball

    def reach(c):
        """Roughly how many seconds a car needs to get to the ball: its momentum counts for or against it, and boost helps."""
        dx, dy, dz = x - c[0], y - c[1], ball[2] - c[2]
        away = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
        going = (c[3] * dx + c[4] * dy + c[5] * dz) / away
        return min(4.0, away / max(500.0, 1100 + .5 * going + (400 if c[6] > 30 else 0)))
    net = lambda c: math.hypot(c[0], 5120 - c[1])
    home = lambda c: (-c[0] * c[3] + (5120 - c[1]) * c[4]) / (net(c) or 1)   # speed towards the net being attacked
    us, them = sorted(map(reach, ours)) + [4.0] * 2, sorted(map(reach, theirs)) + [4.0] * 2
    deep = sorted(theirs, key=net)
    back = [c for c in deep if c[1] > y]
    last, second = (back + [None, None])[:2]
    apart = depth = 0.0
    if second:
        apart, depth = math.dist(last[:2], second[:2]), net(second) - net(last)
    bunched = 1.0 if second and apart < 900 else 0.0
    layered = 1.0 if second and apart >= 900 and depth >= 900 else 0.0
    # How far the best placed defender is from the straight line between the ball and the net.
    length = math.hypot(x, 5120 - y) or 1.0
    lane = min((abs((c[0] - x) * (5120 - y) + (c[1] - y) * x) / length for c in back), default=3000.0)
    nets = [min(net(c), 8000) / 4000 for c in deep] + [2.0] * 3
    front = sorted(min(net(c), 8000) / 4000 for c in ours) + [2.0] * 3
    full = lambda c: c[6] / 255 if c else 0.0
    some = lambda cars, f: sum(f(c) for c in cars) / len(cars) if cars else 0.0
    return [us[0] / 2, us[1] / 4, them[0] / 2, them[1] / 4, near * (them[0] - us[0]) / 2, mid * (them[0] - us[0]) / 2, mid * (them[1] - us[1]) / 4,
            nets[0], nets[1], nets[2], front[0], front[1], front[2], bunched, layered, near * bunched, near * layered, mid * min(depth, 3000) / 3000,
            min(lane, 3000) / 1500, near * min(lane, 3000) / 1500, full(last), near * full(last), some(theirs, full), some(ours, full),
            some(theirs, home) / 2000, some(ours, home) / 2000, home(last) / 2000 if last else 0.0, near * (home(last) / 2000 if last else 0.0)]


def chance(f):
    h = [math.tanh(b + sum(w * v for w, v in zip(row, f))) for row, b in zip(MODEL["w1"], MODEL["b1"])]
    z = MODEL["b2"] + sum(w * v for w, v in zip(MODEL["w2"], h)) + sum(w * v for w, v in zip(MODEL["w0"], f))
    return 1 / (1 + math.exp(-max(-20, min(20, z))))


def view(ball, vel, cars, team_of, team):
    """The same moment turned so that `team` attacks towards +y."""
    s = 1 if team == 0 else -1
    turn = lambda c: (c[0] * s, c[1] * s, c[2], c[3] * s, c[4] * s, c[5], c[6])
    ours, theirs = [], []
    for p, c in cars.items():
        (ours if team_of[p] == team else theirs).append(turn(c))
    return features((ball[0] * s, ball[1] * s, ball[2]), (vel[0] * s, vel[1] * s, vel[2]), ours, theirs)
