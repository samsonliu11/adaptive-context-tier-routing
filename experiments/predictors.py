"""Fit and compare forecasts that a tool loop outgrows a given room.

Fits on train, compares on dev and validation. The chosen logistic forecast is
written to data/risk.json, which the Go policies read. The test split is read
only with --final.
Usage: predictors.py [--starts build/starts_restored.csv] [--final FILE]
"""
import argparse, csv, json, math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent.parent
WINDOWS = [65_536, 131_072, 200_000, 262_144, 304_000, 400_000]
RESERVE = 32_000


def load(path, splits):
    with open(path) as f:
        rows = [r for r in csv.DictReader(f) if splits is None or r["split"] in splits]
    d = {k: np.array([int(r[k]) for r in rows]) for k in ("est", "added", "loops", "growth", "cut", "length")}
    d["g"] = np.array([[int(r[f"g{k}"]) for k in range(1, 9)] for r in rows]).reshape(-1, 8)
    names = {g: i for i, g in enumerate(sorted({r["group"] for r in rows}))}
    d["group"] = np.array([names[r["group"]] for r in rows])
    d["session"] = np.array([r["session"] for r in rows])
    return d


def pairs(d):
    """One row per loop start and window that holds its first request."""
    out = {k: [] for k in ("room", "y", "row", "w")}
    for w in WINDOWS:
        room = w - RESERVE - d["est"]
        i = np.flatnonzero(room >= 0)
        out["room"].append(room[i]); out["y"].append(d["growth"][i] > room[i]); out["row"].append(i); out["w"].append(np.full(len(i), w))
    return {k: np.concatenate(v) for k, v in out.items()}


def curve(growth):
    return [round(float(np.mean(growth > 512 * 2 ** (i / 2))), 6) for i in range(24)]


def tail(t, room):
    t = np.asarray(t)
    x = 2 * np.log2(np.maximum(room, 512) / 512)
    i = np.minimum(x.astype(int), len(t) - 2)
    v = np.where(x >= len(t) - 1, t[-1], t[i] + (x - i) * (t[i + 1] - t[i]))
    return np.where(room < 512, 1 - room / 512 * (1 - t[0]), v)


def session(t, g, room, weight, fade=1.0):
    have = g >= 0
    w = have * fade ** np.arange(8)
    return (weight * tail(t, room) + (w * (g > room[:, None])).sum(1)) / (weight + w.sum(1))


def logit(p):
    p = np.clip(p, 1e-5, 1 - 1e-5)
    return np.log(p / (1 - p))


def lg(x):
    return np.log2(1 + np.maximum(x, 0) / 1024)


def features(t, d, p):
    """The same eight numbers as Risk.Features in src/actr/risk.go."""
    i, g = p["row"], d["g"][p["row"]]
    have = g >= 0
    n = have.sum(1)
    return np.column_stack([np.ones(len(i)), logit(tail(t, p["room"])), logit(session(t, g, p["room"], 8)), (lg(g) * have).sum(1) / (n + 2), np.where(n > 0, lg(g[:, 0]), 0), n / 8,
                            np.log2(1 + d["est"][i] / 1024) - 6, lg(d["added"][i])])


def fit(x, y, ridge=5.0, free=None):
    """Logistic regression; the two curve terms may not turn negative, so that
    more room never means more risk."""
    use = np.ones(x.shape[1], bool) if free is None else np.isin(np.arange(x.shape[1]), free)
    while True:
        b, z = np.zeros(x.shape[1]), x[:, use]
        for _ in range(60):
            q = 1 / (1 + np.exp(-z @ b[use]))
            w = q * (1 - q) + 1e-9
            pen = ridge * np.eye(z.shape[1]); pen[0, 0] = 0
            step = np.linalg.solve((z * w[:, None]).T @ z + pen, z.T @ (y - q) - pen @ b[use])
            b[use] += step
            if abs(step).max() < 1e-9:
                break
        bad = [k for k in (1, 2) if b[k] < 0]
        if not bad:
            return b
        use[bad] = False


def sigmoid(z):
    return 1 / (1 + np.exp(-z))


def bayes(d, p, t):
    """A normal prior on the session's mean log growth, with a mass at zero."""
    g = d["g"][p["row"]]
    have, v = g >= 0, lg(g)
    n = have.sum(1)
    m0, s0, s = t["m"], t["between"], t["within"]
    post = 1 / (1 / s0 ** 2 + n / s ** 2)
    mean = post * (m0 / s0 ** 2 + (v * have).sum(1) / s ** 2)
    x = (np.log2(1 + p["room"] / 1024) - mean) / np.sqrt(post + s ** 2)
    return .5 * np.array([math.erfc(a / math.sqrt(2)) for a in x])


def ece(q, y, bins=10):
    """Expected calibration error over equal-count bins."""
    o = np.argsort(q, kind="stable")
    return sum(abs(q[b].mean() - y[b].mean()) * len(b) for b in np.array_split(o, bins) if len(b)) / len(q)


def score(q, y):
    q = np.clip(q, 1e-6, 1 - 1e-6)
    base = y.mean()
    b = float(np.mean((q - y) ** 2))
    o = np.argsort(q); r = np.empty(len(q)); r[o] = np.arange(len(q))
    # Ranks need ties averaged for the curve-only forecasts.
    u, inv, cnt = np.unique(q, return_inverse=True, return_counts=True)
    r = (np.cumsum(cnt) - (cnt - 1) / 2)[inv]
    pos = y.sum()
    auc = (r[y].sum() - pos * (pos + 1) / 2) / (pos * (len(y) - pos)) if 0 < pos < len(y) else float("nan")
    return dict(n=len(y), rate=round(float(base), 5), brier=round(b, 6), skill=round(1 - b / float(base * (1 - base)), 4), logloss=round(float(-np.mean(np.where(y, np.log(q), np.log(1 - q)))), 5),
                ece=round(float(ece(q, y)), 5), auc=round(float(auc), 4))


def spread(b, x, y, group):
    """Between-group spread of the log-odds: one offset per group, less noise."""
    off, var = [], []
    for g in np.unique(group):
        m, d = group == g, 0.0
        if y[m].sum() < 3:
            continue
        for _ in range(50):
            q = sigmoid(x[m] @ b + d)
            d += (y[m] - q).sum() / max((q * (1 - q)).sum(), 1e-6)
        off.append(d); var.append(1 / max((q * (1 - q)).sum(), 1e-6))
    return round(math.sqrt(max(np.var(off) - np.mean(var), .01)), 3), len(off)


def boot(a, b, y, group, rng, k=1000):
    """Interval of a's Brier score minus b's, resampling repository groups."""
    e = (a - y) ** 2 - (b - y) ** 2
    s, n = np.bincount(group, e), np.bincount(group)
    s, n = s[n > 0], n[n > 0]
    i = rng.integers(0, len(n), (k, len(n)))
    v = s[i].sum(1) / n[i].sum(1)
    return [round(float(x), 6) for x in (e.mean(), *np.quantile(v, [.025, .975]))]


def models(tr):
    """Every forecast as a function of (data, pairs), fitted on train."""
    from sklearn.ensemble import HistGradientBoostingClassifier
    p = pairs(tr)
    t, y = curve(tr["growth"]), p["y"]
    x = features(t, tr, p)
    rich = fit(x, y)
    cuts = np.quantile(tr["est"], [1 / 3, 2 / 3])
    by = [curve(tr["growth"][np.digitize(tr["est"], cuts) == k]) for k in range(3)]
    v = lg(tr["growth"])
    sess = {}
    for s, a in zip(tr["session"], v):
        sess.setdefault(s, []).append(a)
    means = np.array([np.mean(a) for a in sess.values() if len(a) > 2])
    within = math.sqrt(np.mean([np.var(a, ddof=1) for a in sess.values() if len(a) > 2]))
    size = np.mean([1 / len(a) for a in sess.values() if len(a) > 2])
    nb = dict(m=float(v.mean()), within=within, between=math.sqrt(max(means.var() - within ** 2 * size, .05)))

    def raw(d, q):
        i = q["row"]
        return np.column_stack([features(t, d, q), q["room"], d["est"][i], d["added"][i], d["loops"][i], d["g"][i]])
    gbm = HistGradientBoostingClassifier(max_iter=150, learning_rate=.05, max_leaf_nodes=15, min_samples_leaf=200, l2_regularization=5, random_state=1).fit(raw(tr, p), y)

    def terciles(d, q):
        k = np.digitize(d["est"][q["row"]], cuts)
        return np.select([k == j for j in range(3)], [tail(by[j], q["room"]) for j in range(3)])
    out = {"base rate": lambda d, q: np.full(len(q["y"]), y.mean()),
           "curve": lambda d, q: tail(t, q["room"]),
           "curve per context third": terciles}
    for w in (2, 8, 32):
        out[f"session share, weight {w}"] = lambda d, q, w=w: session(t, d["g"][q["row"]], q["room"], w)
    out["session share, fading"] = lambda d, q: session(t, d["g"][q["row"]], q["room"], 8, .7)
    out["normal Bayes"] = lambda d, q: bayes(d, q, nb)
    out["logistic, curve only"] = lambda d, q, b=fit(x, y, free=[0, 1]): sigmoid(features(t, d, q) @ b)
    out["logistic, no session"] = lambda d, q, b=fit(x, y, free=[0, 1, 6, 7]): sigmoid(features(t, d, q) @ b)
    out["logistic"] = lambda d, q: sigmoid(features(t, d, q) @ rich)
    out["boosted trees"] = lambda d, q: gbm.predict_proba(raw(d, q))[:, 1]
    tau, groups = spread(rich, x, y, tr["group"][p["row"]])
    g = np.sort(tr["growth"])
    edges, bins, prev = [0] + [512 * 2 ** i for i in range(12)] + [2 ** 31], [], -1
    for e in edges:
        k = (tr["growth"] > prev) & (tr["growth"] <= e)
        if k.sum() < 10:  # too few to average: go on from the last bin
            last = bins[-1]
            bins.append(dict(upto=e, growth=2 * last["growth"], requests=round(1.7 * last["requests"], 2)))
        else:
            bins.append(dict(upto=e, growth=round(float(tr["growth"][k].mean()), 1), requests=round(float(tr["length"][k].mean()), 2)))
        prev = e
    client = json.loads((ROOT / "data/client.json").read_text())
    # The same forecast without its inputs, for the ablation.
    out["reduced"] = {"curve": [round(float(c), 6) for c in fit(x, y, free=[0, 1])], "nosession": [round(float(c), 6) for c in fit(x, y, free=[0, 1, 6, 7])]}
    risk = dict(client=client, bins=bins, growth=[int(g[(2 * i + 1) * len(g) // 32]) for i in range(16)], tail=t, coef=[round(float(c), 6) for c in rich], tau=tau)
    return out, risk, groups


def reserve(d, growth, q, adapt):
    """Coverage of a growth reserve at level q: fixed, or adaptive conformal."""
    pool, miss, size, level, last = np.asarray(growth), 0, [], {}, {}
    for s, g, own in zip(d["session"], d["growth"], d["g"]):
        a = level.get(s, q)
        v = np.sort(np.concatenate([pool, own[own >= 0]]))
        r = v[min(max(math.ceil(a * len(v)) - 1, 0), len(v) - 1)]
        miss += g > r; size.append(r)
        if adapt:
            level[s] = min(max(a + .05 * ((g > r) - (1 - q)), .05), .99)
    return round(1 - miss / len(size), 4), round(float(np.mean(size)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--starts", default="build/starts_restored.csv")
    ap.add_argument("--final", help="directory with the starts-*.csv of scripts/evaluate.sh")
    ap.add_argument("--out", help="with --final: the JSON to write")
    ap.add_argument("--only-fit", help="fit on every row of --starts and write this file")
    a = ap.parse_args()
    if a.only_fit:
        (ROOT / a.only_fit).write_text(json.dumps(models(load(ROOT / a.starts, None))[1]) + "\n")
        raise SystemExit
    tr = load(ROOT / a.starts, ["train"])
    fitted, risk, groups = models(tr)
    reduced = fitted.pop("reduced")
    rng = np.random.default_rng(3)
    result = dict(risk=risk, groups_behind_tau=groups, train_starts=len(tr["est"]), sets={}, reserve={})
    names = ["dev", "validation"] if not a.final else ["test", "test-early", "test-later", "pi", "agentlogs", "validation"]
    for s in names:
        if not a.final:
            d = load(ROOT / a.starts, [s])
        elif s in ("pi", "agentlogs"):
            f = Path(a.final) / f"starts-{s}.csv"
            if not f.exists():
                continue
            d = load(f, None)
        else:
            d = load(Path(a.final) / "starts-swechat.csv", [s])
        if not len(d["est"]):
            continue
        p = pairs(d)
        q = {n: f(d, p) for n, f in fitted.items()}
        g = d["group"][p["row"]]
        result["sets"][s] = {n: dict(score(v, p["y"]), against_curve=boot(v, q["curve"], p["y"], g, rng), per_window={int(w): score(v[p["w"] == w], p["y"][p["w"] == w]) for w in WINDOWS if 0 < p["y"][p["w"] == w].sum()}) for n, v in q.items()}
        bins = []
        for n in ("curve", "session share, weight 8", "logistic", "boosted trees"):
            o = np.argsort(q[n], kind="stable")
            bins += [dict(model=n, predicted=round(float(q[n][b].mean()), 5), observed=round(float(p["y"][b].mean()), 5), n=len(b)) for b in np.array_split(o, 10)]
        result["sets"][s]["calibration"] = bins
        result["reserve"][s] = {f"{lv}{' adaptive' if ad else ''}": reserve(d, risk["growth"], lv, ad) for lv in (.5, .8, .9) for ad in (False, True)}
        print(f"== {s}: {len(d['est'])} loops, {len(p['y'])} pairs")
        for n in q:
            r = result["sets"][s][n]
            print(f"  {n:26} brier {r['brier']:.5f} skill {r['skill']:+.3f} logloss {r['logloss']:.4f} ece {r['ece']:.4f} auc {r['auc']:.3f}  vs curve {r['against_curve']}")
        print("  reserve coverage, mean size", result["reserve"][s])
    if not a.final:
        (ROOT / "data/risk.json").write_text(json.dumps(risk) + "\n")
        for n, c in reduced.items():
            (ROOT / f"data/risk_{n}.json").write_text(json.dumps(dict(risk, coef=c)) + "\n")
        print(risk, "groups", groups)
    Path(a.out or ROOT / "results/validation/predictors_dev.json").write_text(json.dumps(result, indent=1) + "\n")
