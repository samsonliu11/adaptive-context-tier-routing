"""Turn the rows of scripts/evaluate.sh into the tables of the report.

Usage: analyze.py ROWS_DIR OUT_DIR
Clusters are repositories (trace) or seeds (synthetic). Intervals are 95%
percentile bootstrap intervals over clusters, paired across policies.
"""
import csv, json, sys
from collections import defaultdict
from pathlib import Path

import numpy as np

RESAMPLES, FLIPS = 10_000, 20_000
PRIMARY = ["R-anthropic-tok30", "R-openai-maxin", "S-mono"]
KS = [.17, .5, 2, 10]
GRID = [0, .01, .05, .1, .17, .25, .5, 1, 2, 5, 10, 25, 50, 100]
NUM = ["sessions", "completed", "requests", "forced", "unavoidable", "truncated", "switches", "oscillations", "promotions", "demotions", "violations", "forecasts", "asked", "cost", "summary", "invalidation", "latency"]


class Table:
    """Cluster totals, indexed by pool, policy and label."""

    def __init__(self, path, scenario=None, by="cluster"):
        rows = defaultdict(lambda: defaultdict(lambda: np.zeros(len(NUM))))
        with open(path) as f:
            for r in csv.DictReader(f):
                if scenario and not scenario(r["scenario"]):
                    continue
                rows[r["pool"], r["policy"], r["label"]][r[by]] += [float(r[k]) for k in NUM]
        self.clusters = sorted({c for v in rows.values() for c in v})
        at = {c: i for i, c in enumerate(self.clusters)}
        self.v = {}
        for k, d in rows.items():
            a = np.zeros((len(at), len(NUM)))
            for c, x in d.items():
                a[at[c]] = x
            self.v[k] = a
        rng = np.random.default_rng(20261226)
        n = len(self.clusters)
        if not n:
            return
        self.w = rng.multinomial(n, np.full(n, 1 / n), RESAMPLES).astype(float)
        self.sign = rng.choice([-1.0, 1.0], (FLIPS, n))

    def pools(self):
        return list(dict.fromkeys(k[0] for k in self.v))

    def policies(self, pool):
        return list(dict.fromkeys(k[1] for k in self.v if k[0] == pool))

    def get(self, pool, policy, k=None, label=None):
        if label is None:
            label = f"loss={k:g}" if (pool, policy, f"loss={k:g}") in self.v else ""
        return self.v[pool, policy, label]

    def col(self, a, name):
        return a[:, NUM.index(name)]

    def j(self, pool, policy, k, label=None):
        a = self.get(pool, policy, k, label)
        return self.col(a, "cost") + k * self.col(a, "forced")

    def ratio(self, num, den):
        """num/den - 1 of the totals, its interval, and a sign-flip p-value."""
        d = self.w @ den
        b = np.divide(self.w @ num, d, out=np.full(len(d), np.nan), where=d > 0) - 1
        diff = num - den
        p = (1 + (abs(self.sign @ diff) >= abs(diff.sum()) - 1e-12).sum()) / (1 + FLIPS)
        lo, hi = np.nanquantile(b, [.025, .975])
        return num.sum() / den.sum() - 1, lo, hi, p


def write(path, head, rows):
    with open(path, "w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows([[f"{x:.6g}" if isinstance(x, float) else x for x in r] for r in rows])


def holm(ps):
    order, out, top = np.argsort(ps), [0.0] * len(ps), 0.0
    for i, k in enumerate(order):
        top = max(top, min(1.0, ps[k] * (len(ps) - i)))
        out[k] = top
    return out


def primary(t):
    """The confirmatory family of the plan."""
    pairs = [("P1", "M-hybrid", "A-stateless", KS), ("P2", "M-hybrid", "J-utility+risk", [2, 10]), ("P3", "M-hybrid", "I-utility", KS)]
    rows = []
    for name, a, b, ks in pairs:
        for pool in PRIMARY:
            for k in ks:
                rows.append([name, a, b, pool, k, *map(float, t.ratio(t.j(pool, a, k), t.j(pool, b, k)))])
    for r, p in zip(rows, holm([r[-1] for r in rows])):
        r.append(float(p))
    return rows


def policies(t, name, ks):
    rows = []
    for pool in t.pools():
        for pol in t.policies(pool):
            for k in ks:
                a = t.get(pool, pol, k)
                s = dict(zip(NUM, a.sum(0)))
                per = 1000 / s["requests"]
                rows.append([name, pool, pol, k, s["cost"], *map(float, t.ratio(t.col(a, "cost"), t.col(t.get(pool, "A-stateless", k), "cost"))[:3]), s["forced"] * per, s["unavoidable"] * per, s["switches"] * per,
                             s["oscillations"] * per, s["invalidation"], s["summary"], s["latency"] / s["requests"], s["completed"] / s["sessions"], s["violations"], s["forecasts"] / max(s["asked"], 1),
                             *map(float, t.ratio(t.j(pool, pol, k), t.j(pool, "A-stateless", k))[:3])])
    return rows


POLICY_HEAD = ["data", "pool", "policy", "K", "cost_usd", "cost_vs_A", "low", "high", "refused_per_1000", "unavoidable_per_1000", "switches_per_1000", "oscillations_per_1000", "invalidation_usd", "summary_usd",
               "modelled_seconds_per_request", "sessions_completed", "violations", "forecasts_per_decision", "J_vs_A", "J_low", "J_high"]


def crossing(d):
    """Smallest K above which the curve d(K) on GRID stays below zero."""
    if d[-1] >= 0:
        return np.inf
    i = len(d) - 1
    while i > 0 and d[i - 1] < 0:
        i -= 1
    if i == 0:
        return 0.0
    x0, x1 = GRID[i - 1], GRID[i]
    return x0 + (x1 - x0) * d[i - 1] / (d[i - 1] - d[i])


def breakeven(t):
    rows = []
    for pool in t.pools():
        for base in ("A-stateless", "B-widest", "I-utility"):
            for pol in t.policies(pool):
                if pol == base:
                    continue
                d = np.array([t.j(pool, pol, k) - t.j(pool, base, k) for k in GRID])
                if abs(d).max() < 1e-9:
                    rows.append([pool, pol, base, "same decisions", "", "", ""])
                    continue
                b = t.w[:2000] @ d.T
                c = np.array([crossing(x) for x in b])
                lo, hi = np.quantile(c, [.025, .975], method="nearest")
                rows.append([pool, pol, base, float(crossing(d.sum(1))), float(lo), float(hi), float(np.isfinite(c).mean())])
    return rows


def oracle(path, name):
    """Regret where the optimum was found; the history is kept."""
    j, bad = defaultdict(dict), set()
    with open(path) as f:
        for r in csv.DictReader(f):
            j[r["pool"], r["cluster"] + "/" + r["session"]][r["policy"], r["label"]] = float(r["cost"]), float(r["forced"]) + float(r["unavoidable"])
    rows = []
    pools = list(dict.fromkeys(k[0] for k in j))
    for pool in pools:
        cells = {k[1]: v for k, v in j.items() if k[0] == pool}
        for k in KS:
            lab = f"loss={k:g}"
            ok = [c for c, v in cells.items() if not np.isnan(v["N-oracle", lab][0])]
            best = np.array([cells[c]["N-oracle", lab][0] for c in ok])
            for pol in dict.fromkeys(p for p, _ in cells[ok[0]]):
                if pol == "N-oracle":
                    continue
                v = [cells[c].get((pol, lab)) or cells[c][pol, ""] for c in ok]
                x = np.array([a + k * b for a, b in v])
                rows.append([name, pool, k, pol, len(ok), len(cells), float(x.sum() / best.sum() - 1), float(np.median(x / best) - 1), float(np.quantile(x / best, .95) - 1), int((x < best - 1e-6).sum())])
    return rows


if __name__ == "__main__":
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    main = Table(src / "main.csv")
    write(out / "primary.csv", ["test", "policy", "against", "pool", "K", "J_ratio_minus_1", "low", "high", "p", "p_holm"], primary(main))
    write(out / "breakeven.csv", ["pool", "policy", "against", "K_usd", "low", "high", "share_of_resamples_that_cross"], breakeven(main))
    rows = policies(main, "test", GRID)
    sizes = {"test": (len(main.clusters), *map(int, main.get("S-mono", "A-stateless", .5).sum(0)[[0, 2]]))}
    for n in ("early", "pi", "agentlogs"):
        if (src / f"{n}.csv").exists():
            names = ["test-early", "test-later"] if n == "early" else [n]
            for s in names:
                t = Table(src / f"{n}.csv", (lambda x, s=s: x == s) if n == "early" else None)
                if t.clusters:
                    rows += policies(t, s, KS)
                    sizes[s] = (len(t.clusters), *map(int, t.get("S-mono", "A-stateless", .5).sum(0)[[0, 2]]))
    write(out / "policies.csv", POLICY_HEAD, rows)
    rows = []
    with open(src / "synthetic.csv") as f:
        scenarios = list(dict.fromkeys(r["scenario"] for r in csv.DictReader(f)))
    total = 0
    for kind in ("synthetic", "synthetic-transfer"):
        t = Table(src / f"{kind}.csv", lambda s: s not in ("15-expensive-wide", "16-wide-cheaper"))
        rows += policies(t, kind + ": all S-mono scenarios", KS)
        if kind == "synthetic":
            for s in scenarios:
                t = Table(src / "synthetic.csv", lambda x, s=s: x == s)
                total += int(t.get(t.pools()[0], "A-stateless", .5).sum(0)[0])
                rows += policies(t, s, KS)
    sizes["synthetic"] = (len(t.clusters), total, 0)
    write(out / "synthetic.csv", POLICY_HEAD, rows)
    write(out / "regret.csv", ["data", "pool", "K", "policy", "solved", "sessions", "regret_of_totals", "median_regret", "p95_regret", "below_optimum"], oracle(src / "oracle.csv", "trace") + oracle(src / "oracle-synthetic.csv", "synthetic"))

    t = Table(src / "ablation.csv")
    rows = []
    for pool in PRIMARY:
        for k in KS:
            full = t.j(pool, "M-hybrid", k, f"M loss={k:g}")
            for (p, pol, lab) in t.v:
                if p == pool and (lab.endswith(f" loss={k:g}") or "loss=" not in lab) and pol != "A-stateless":
                    rows.append([pool, k, lab.split(" loss=")[0], *map(float, t.ratio(t.j(pool, pol, k, lab), full)[:3]), float(t.col(t.get(pool, pol, label=lab), "forecasts").sum() / max(t.col(t.get(pool, pol, label=lab), "asked").sum(), 1))])
            for r, n in (("curve", "forecast from the curve only"), ("nosession", "forecast without the session's past")):
                u = Table(src / f"ablation-{r}.csv")
                rows.append([pool, k, n, *map(float, t.ratio(u.j(pool, "M-hybrid", k), full)[:3]), 1.0])
    write(out / "ablation.csv", ["pool", "K", "variant", "J_vs_M", "low", "high", "forecasts_per_decision"], rows)

    rows = []
    for n in ["reserve-0", "reserve-8000", "reserve-64000", "reserve-128000", "unlocked", "recorded", "exact", "keep", "client-v01"]:
        rows += policies(Table(src / f"{n}.csv"), n, KS)
    write(out / "sensitivity.csv", POLICY_HEAD, rows)
    (out / "sizes.json").write_text(json.dumps({k: dict(clusters=v[0], sessions=v[1], requests=v[2]) for k, v in sizes.items()}, indent=1) + "\n")
    print(json.dumps(sizes))
