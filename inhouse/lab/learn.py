"""Keeps the two models learning: threat (a goal within five seconds) and shot chance.

Every replay that is read leaves a small file of lessons: numbers only, no names. python learn.py FOLDER trains a new
version on them plus the starter set (base.npz). One game in five is never trained on. The new version is only used if
it does better than the current one on those, and no worse on the starter set's own test games.
"""
import json
import math
import os
import sys
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEST_GAMES = 10  # new games that were kept apart, before they can decide anything
MOST = 1500  # newest games to learn from
KEEP = 6  # of the moments without a goal, one in KEEP is used and counts KEEP times
HIDDEN = 16


def save(path, lessons):
    import numpy as np
    np.savez_compressed(path, rows=np.array(lessons["rows"], np.float32).reshape(-1, 64), shots=np.array(lessons["shots"], np.float32).reshape(-1, 8))


def turned(rows, seed=0, keep=KEEP):
    """Saved moments as the model's inputs, from both teams' side: (inputs, goal or not, weight)."""
    import numpy as np
    import threat
    X, y, w, pick = [], [], [], np.random.default_rng(seed)
    for r in rows:
        cars, team = {}, {}
        for j in range(8):
            c = r[8 + j * 7:15 + j * 7]
            if c[0] == c[0]:
                cars[j], team[j] = [float(v) for v in c], j // 4
        for side in (0, 1):
            goal = r[6 + side]
            if goal or pick.integers(keep) == 0:
                X.append(threat.view([float(v) for v in r[:3]], [float(v) for v in r[3:6]], cars, team, side))
                y.append(goal)
                w.append(1 if goal else keep)
    return np.array(X, np.float16).reshape(len(X), -1), np.array(y, np.float32), np.array(w, np.float32)


def train(X, y, w, steps=4000, seed=0):
    """A small network plus a straight line, as threat.chance reads it."""
    import numpy as np
    some = X[::max(1, len(X) // 60000)].astype(np.float32)
    weigh = w[::max(1, len(X) // 60000)]
    m = np.average(some, 0, weigh)
    s = np.sqrt(np.average((some - m) ** 2, 0, weigh)) + 1e-3
    r, n = np.random.default_rng(seed), X.shape[1]
    P = [p.astype(np.float32) for p in (r.normal(0, .2, (HIDDEN, n)), np.zeros(HIDDEN), r.normal(0, .1, HIDDEN), np.zeros(n), np.array([-3.]))]
    a, b = [p * 0 for p in P], [p * 0 for p in P]
    for k in range(1, steps + 1):
        i = r.integers(0, len(y), 2048)
        x = ((X[i].astype(np.float32) - m) / s).astype(np.float32)
        h = np.tanh(x @ P[0].T + P[1])
        p = 1 / (1 + np.exp(-(h @ P[2] + x @ P[3] + P[4][0])))
        e = (p - y[i]) * w[i] / w[i].sum()
        d = np.outer(e, P[2]) * (1 - h * h)
        g = [d.T @ x + 3e-4 * P[0], d.sum(0), h.T @ e + 1e-4 * P[2], x.T @ e + 3e-4 * P[3], np.array([e.sum()])]
        rate = .01 * (1 - k / steps) + .0003
        for j in range(5):
            a[j] = .9 * a[j] + .1 * g[j]
            b[j] = .999 * b[j] + .001 * g[j] ** 2
            P[j] = P[j] - (rate * (a[j] / (1 - .9 ** k)) / (np.sqrt(b[j] / (1 - .999 ** k)) + 1e-8)).astype(np.float32)
    w1, w0 = P[0] / s, P[3] / s
    return {"w1": w1.round(5).tolist(), "b1": (P[1] - w1 @ m).round(5).tolist(), "w2": P[2].round(5).tolist(), "w0": w0.round(5).tolist(), "b2": round(float(P[4][0] - w0 @ m), 5)}


def said(M, X):
    import numpy as np
    X = X.astype(np.float32)
    return 1 / (1 + np.exp(-np.clip(np.tanh(X @ np.array(M["w1"]).T + M["b1"]) @ np.array(M["w2"]) + X @ np.array(M["w0"]) + M["b2"], -20, 20)))


def line(F, y):
    """Shot chance: a plain logistic fit."""
    import numpy as np
    m, s = F.mean(0), F.std(0) + 1e-6
    Z, c = np.c_[np.ones(len(F)), (F - m) / s], np.zeros(F.shape[1] + 1)
    for _ in range(25):
        p = 1 / (1 + np.exp(-np.clip(Z @ c, -20, 20)))
        c = c + np.linalg.solve((Z * (p * (1 - p))[:, None]).T @ Z + np.eye(len(c)), Z.T @ (y - p) - c * (np.arange(len(c)) > 0))
    return {"b": round(float(c[0]), 5), "w": c[1:].round(5).tolist(), "m": m.round(5).tolist(), "s": s.round(5).tolist()}


def shot(M, F):
    import numpy as np
    return 1 / (1 + np.exp(-(M["b"] + (F - np.array(M["m"])) / np.array(M["s"]) @ np.array(M["w"]))))


def loss(p, y, w=None):
    import numpy as np
    return float(np.average(-(y * np.log(p + 1e-7) + (1 - y) * np.log(1 - p + 1e-7)), weights=w))


def ranks(p, y, w=None):
    """How often a goal moment gets the higher number than a quiet one."""
    import numpy as np
    w = np.ones(len(y)) if w is None else w
    o = np.argsort(p, kind="stable")
    y, w = y[o], w[o]
    quiet = np.cumsum(w * (1 - y))
    return float((w * y * (quiet - w * (1 - y) / 2)).sum() / ((w * y).sum() * (w * (1 - y)).sum()))


def better(now, new):
    """Each a list with the loss of every test game. The gain has to be larger than luck would explain."""
    gain = [a - b for a, b in zip(now, new)]
    mean = sum(gain) / len(gain)
    spread = math.sqrt(sum((g - mean) ** 2 for g in gain) / max(1, len(gain) - 1) / len(gain))
    return mean > 0 and mean > spread


def test_game(name):
    return zlib.crc32(name.encode()) % 5 == 0


def improve(folder, base, now):
    """Returns (model, what happened). The model is `now` itself when nothing better came out."""
    import numpy as np
    files = sorted(Path(folder).glob("*.npz"), key=lambda f: f.stat().st_mtime)[-MOST:]
    kept, used, moments = [], [], 0
    shots, goals = [], []
    for f in files:
        try:
            with np.load(f) as z:
                rows, shot_rows = z["rows"], z["shots"]
        except Exception:  # a damaged file shouldn't stop the rest
            continue
        made = turned(rows, zlib.crc32(f.stem.encode()))
        if test_game(f.stem):
            kept.append((made, shot_rows))
        else:
            used.append(made)
            moments += len(rows)
            shots.append(shot_rows)
    if len(kept) < TEST_GAMES or not used:
        return now, f"waiting: {len(kept)} of {TEST_GAMES} test games so far"
    with np.load(base) as z:
        B = {k: z[k] for k in z.files}
    X, y, w = (np.concatenate([B[k]] + [u[i] for u in used]) for i, k in enumerate(("x", "y", "w")))
    new, out, notes = train(X, y, w), dict(now), []
    del X
    each = lambda M: [loss(said(M, k[0]), k[1], k[2]) for k, _ in kept if len(k[1])]
    guard = lambda M: loss(said(M, B["tx"]), B["ty"], B["tw"])
    if better(each(now), each(new)) and guard(new) < guard(now) * 1.005:
        out.update(new)
        out["made"] = {**now["made"], "games": int(B["games"]) + len(used), "moments": int(B["moments"]) + moments,
                       "right": round(100 * ranks(np.concatenate([said(new, k[0]) for k, _ in kept] + [said(new, B["tx"])]), np.concatenate([k[1] for k, _ in kept] + [B["ty"]]), np.concatenate([k[2] for k, _ in kept] + [B["tw"]])))}
        notes.append("threat got better")
    S = np.concatenate([B["s"]] + shots)
    T = np.concatenate([s for _, s in kept])
    if len(T) >= 60 and 0 < T[:, 7].sum() < len(T):
        fresh = line(S[:, :7].astype(float), S[:, 7])
        one = lambda M: [float(v) for v in -(T[:, 7] * np.log(shot(M, T[:, :7]) + 1e-7) + (1 - T[:, 7]) * np.log(1 - shot(M, T[:, :7]) + 1e-7))]
        keep = lambda M: loss(shot(M, B["ts"][:, :7]), B["ts"][:, 7])
        if better(one(now["xg"]), one(fresh)) and keep(fresh) < keep(now["xg"]) * 1.005:
            A = np.concatenate([T, B["ts"]])
            out["xg"] = fresh
            out["made"] = {**out["made"], "shots": len(S), "shots_right": round(100 * ranks(shot(fresh, A[:, :7]), A[:, 7]))}
            notes.append("shot chance got better")
    if notes:
        out["made"]["at"] = int(time.time())
    return out, " and ".join(notes) or "no better than the current version, so nothing changed"


def fits(model):
    """Whether a saved model belongs to this version of the code."""
    import threat
    try:
        return len(model["w0"]) == len(threat.MODEL["w0"]) == len(model["w1"][0]) and len(model["xg"]["w"]) == 7 and bool(model["made"]["games"])
    except (KeyError, TypeError, IndexError):
        return False


def use(path):
    """Use a model trained on this server, if there is one."""
    import threat
    try:
        model = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if fits(model):
        threat.MODEL = model


if __name__ == "__main__":
    try:  # if the server runs out of memory, Linux should stop this and never the bot
        Path("/proc/self/oom_score_adj").write_text("1000")
        os.nice(19)
    except (OSError, AttributeError):
        pass
    import threat
    target = Path(sys.argv[1]) / "model.json"
    use(target)
    model, note = improve(Path(sys.argv[1]) / "lessons", HERE / "base.npz", threat.MODEL)
    if model is not threat.MODEL and model != threat.MODEL:
        part = target.with_suffix(".part")
        part.write_text(json.dumps(model), encoding="utf-8")
        part.replace(target)
    print(note)
