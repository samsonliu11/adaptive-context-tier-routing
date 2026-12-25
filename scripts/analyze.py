"""Turn results/raw into the tables of the report. Writes results/*.csv and results/summary.json."""
import csv, gzip, json, math
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parent.parent
K, B, FLIPS = 0.5, 10_000, 20_000
SKIP = {"scenario", "cluster", "session", "pool", "policy", "label"}
MONO = "synthetic S-mono"
I, A, W, V, S = "I-release", "A-widest", "W-utility+risk", "V-utility", "0-stateless"
CELLS = [("synth", MONO), ("trace", "S-mono"), ("trace", "R-anthropic"), ("trace", "R-openai")]


def load(name, group=None):
    """{cell: {policy: {cluster: totals}}}; a cell is a pool, or group(row)."""
    out = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(float))))
    with gzip.open(root / f"results/raw/{name}.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            if group:
                cell = group(r)
            else:
                cell = MONO if name.endswith("synth") and r["pool"] == "S-mono" else r["pool"]
            t = out[cell][r["policy"] + (f" [{r['label']}]" if r["label"] else "")][r["cluster"]]
            for k, v in r.items():
                if k not in SKIP:
                    t[k] += float(v)
    return out


def matrix(cell, policy, fields):
    keys = sorted(cell[policy])
    return np.array([[cell[policy][k][f] for f in fields] for k in keys])


@lru_cache
def weights(n, seed=1):
    r = np.random.default_rng(seed)
    return r.multinomial(n, np.full(n, 1 / n), size=B).astype(float)


def ci(x):
    return [float(v) for v in np.percentile(x, [2.5, 97.5], method="nearest")]


def objective(m, k=K):
    return m[:, 0] + k * m[:, 1]


def flip(d, seed=2):
    """Two-sided sign-flip test of a zero sum of paired differences."""
    d = d[np.abs(d) > 1e-12]
    if not len(d):
        return 1.0
    r = np.random.default_rng(seed)
    s = np.array([np.abs((r.integers(0, 2, (1000, len(d))) * 2 - 1) @ d) for _ in range(FLIPS // 1000)])
    return float((1 + (s >= abs(d.sum()) - 1e-12).sum()) / (1 + s.size))


def write(name, head, rows):
    with open(root / f"results/{name}.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows([[f"{v:.6g}" if isinstance(v, float) else v for v in r] for r in rows])


F = ["cost", "forced", "requests"]


def overview(name, group=None):
    rows = []
    for cell, ps in load(name, group).items():
        base = matrix(ps, "A-widest", F) if "A-widest" in ps else None
        for p in ps:
            t = defaultdict(float)
            for c in ps[p].values():
                for k, v in c.items():
                    t[k] += v
            m, n = matrix(ps, p, F), t["requests"]
            w = weights(len(m))
            tot = w @ m
            row = [cell, p, int(t["sessions"]), int(n), t["cost"], *ci(tot[:, 0])]
            row += [t["cost"] / (n - t["failed"]) if n > t["failed"] else math.nan, t["cost"] / t["completed"] if t["completed"] else math.nan]
            row += [1000 * t[k] / n for k in ("forced", "unavoidable", "truncated", "switches", "oscillations")]
            row += [t["invalidation"], t["latency"] / n, t["cost"] + K * t["forced"], int(t["failed"]), int(t["violations"]), t["within_budget"] / n]
            if base is not None:
                b = w @ base
                row += [t["cost"] / base[:, 0].sum(), *ci(tot[:, 0] / b[:, 0])]
            else:
                row += [math.nan] * 3
            rows.append(row)
    return rows


OVER = ["cell", "policy", "sessions", "requests", "cost_usd", "cost_lo", "cost_hi", "cost_per_served_request", "cost_per_completed_session",
        "forced_per_1k", "unavoidable_per_1k", "truncated_per_1k", "switches_per_1k", "oscillations_per_1k", "invalidation_usd",
        "simulated_latency_s_per_request", "J_usd", "failed", "constraint_violations", "share_within_budget", "cost_vs_A", "vs_A_lo", "vs_A_hi"]


def compare(cell, a, b, outcome, k=K):
    """a against b: estimate, interval and p. Costs and J as ratios, forced compactions as a difference per 1,000."""
    x, y = matrix(cell, a, F), matrix(cell, b, F)
    w = weights(len(x))
    if outcome == "forced":
        d = x[:, 1] - y[:, 1]
        # Each policy sees the same requests.
        return 1000 * d.sum() / x[:, 2].sum(), ci(1000 * (w @ d) / (w @ x[:, 2])), flip(d)
    u, v = (x[:, 0], y[:, 0]) if outcome == "cost" else (objective(x, k), objective(y, k))
    return u.sum() / v.sum(), ci((w @ u) / (w @ v)), flip(u - v)


def primary():
    main_runs = {"synth": load("main_synth"), "trace": load("main_trace")}
    tests = [("P1", I, A, "cost"), ("P2", I, A, "forced"), ("P3", W, V, "forced"), ("P4", I, W, "J"), ("P5", I, S, "J")]
    rows = []
    for pid, a, b, out in tests:
        for s, c in CELLS:
            est, (lo, hi), p = compare(main_runs[s][c], a, b, out)
            rows.append([pid, s, c, a, b, out, est, lo, hi, p])
    family = sorted((r for r in rows if r[0] != "P2"), key=lambda r: r[-1])
    running = 0.0
    adj = {}
    for i, r in enumerate(family):
        running = max(running, min(1, r[-1] * (len(family) - i)))
        adj[r[0], r[1], r[2]] = running
    write("primary", ["test", "set", "cell", "policy", "against", "outcome", "estimate", "ci_lo", "ci_hi", "p", "p_holm"],
          [r + [adj.get((r[0], r[1], r[2]), "")] for r in rows])

    total = {s: {c: {p: {k: sum(v[k] for v in d.values()) for k in ("cost", "forced", "requests", "violations", "failed")} for p, d in ps.items()}
                 for c, ps in m.items()} for s, m in main_runs.items()}
    summary = {"totals": total}
    summary["violations"] = sum(v["violations"] for s in total.values() for c in s.values() for v in c.values())
    (root / "results/summary.json").write_text(json.dumps(summary, indent=1) + "\n")


def frontier():
    write("frontier", OVER, [[f"{s} {r[0]}", *r[1:]] for s in ("synth", "trace") for r in overview(f"frontier_{s}")])


def overviews(part):
    if part == "main":
        for name in ("synth", "trace"):
            write(f"overview_{name}", OVER, overview(f"main_{name}"))
        write("scenarios", OVER, overview("main_synth", lambda r: r["scenario"]))
    elif part == "trace_settings":
        write(part, OVER, [[f"{n} {r[0]}", *r[1:]] for n in ("gap5", "gap30", "reserve8k", "reserve64k") for r in overview(f"{n}_trace")])
    elif part == "realpools_synth":
        write(part, OVER, overview(part))
    else:
        write(part, OVER, [[f"synth {r[0]}" if s == "synth" else f"trace {r[0]}", *r[1:]] for s in ("synth", "trace") for r in overview(f"{part}_{s}")])


def k_sweep():
    # J over K. W, I and H are told the K they are judged by.
    rows, cross = [], []
    grid = [0, .05, .1, .25, .5, 1, 2, 5]
    for s, c in CELLS:
        cell = load(f"frontier_{s}")[c]
        for k in grid:
            rivals = {S: S, A: A, V: V, "E-hysteresis": "E-hysteresis [low=0.7]", "H-voc": f"H-voc [loss={k:g}]",
                      W: f"{W} [loss={k:g}]", I: f"{I} [loss={k:g}]"}
            base = objective(matrix(cell, S, F), k)
            w = weights(len(base))
            for label, p in rivals.items():
                x = objective(matrix(cell, p, F), k)
                rows.append([s, c, k, label, float(x.sum()), float(x.sum() / base.sum()), *ci((w @ x) / (w @ base))])
    write("k_sweep", ["set", "cell", "K_usd", "policy", "J_usd", "J_vs_stateless", "ci_lo", "ci_hi"], rows)

    # The K at which one fixed setting overtakes another.
    for s, c in CELLS:
        cell = load(f"frontier_{s}")[c]
        x0 = matrix(cell, S, F)
        w = weights(len(x0))
        for p in (A, f"{W} [loss=0.5]", f"{I} [loss=0.5]", f"{W} [loss=1]", f"{I} [loss=1]"):
            d = matrix(cell, p, F) - x0
            with np.errstate(divide="ignore", invalid="ignore"):
                b = -(w @ d[:, 0]) / (w @ d[:, 1])
            saved = -d[:, 1].sum()
            cross.append([s, c, p, float(d[:, 0].sum() / saved) if saved > 0 else math.nan, *(ci(b) if saved > 0 else [math.nan] * 2)])
    write("break_even_K", ["set", "cell", "policy", "K_usd_against_stateless", "ci_lo", "ci_hi"], cross)


def regret():
    # Regret: J of a run that keeps its history over the oracle's.
    rows = []
    for name in ("synth", "trace"):
        def group(r):
            return r["scenario"] if name == "synth" else r["pool"]
        for c, ps in load(f"oracle_{name}", group).items():
            fields = ["cost", "forced", "unavoidable", "sessions"]
            z = matrix(ps, "Z-oracle", fields)[:, 0]
            w = weights(len(z))
            for p in ps:
                m = matrix(ps, p, fields)
                x = m[:, 0] + (K * (m[:, 1] + m[:, 2]) if p != "Z-oracle" else 0)
                rows.append([name, c, p, float(x.sum() / z.sum()), *ci((w @ x) / (w @ z))])
    write("regret", ["set", "cell", "policy", "J_over_oracle", "ci_lo", "ci_hi"], rows)


def sessions():
    # The worst session of each policy against widest-served.
    rows = []
    for s in ("synth", "trace"):
        by = defaultdict(dict)
        with gzip.open(root / f"results/raw/main_{s}.csv.gz", "rt") as f:
            for r in csv.DictReader(f):
                if (s, MONO if s == "synth" and r["pool"] == "S-mono" else r["pool"]) in CELLS:
                    by[r["pool"], r["session"]][r["policy"]] = (float(r["cost"]), float(r["forced"]))
        for pool in sorted({p for p, _ in by}):
            ses = [v for (p, _), v in by.items() if p == pool]
            for p in ses[0]:
                x = np.array([v[p] for v in ses])
                a = np.array([v[A] for v in ses])
                q = x[:, 0] / a[:, 0]
                rows.append([s, pool, p, len(ses), *[float(v) for v in np.percentile(q, [5, 50, 95, 100])], float((q > 1.0001).mean()), float((q < .9999).mean()),
                             float(np.percentile(x[:, 0], 99)), int(x[:, 1].max())])
    write("sessions", ["set", "pool", "policy", "sessions", "cost_vs_A_p5", "p50", "p95", "max", "share_dearer_than_A", "share_cheaper_than_A",
                       "p99_session_cost", "max_forced_in_session"], rows)


def calibration():
    """Forecast against outcome per bin of the forecast, with intervals over clusters."""
    rows = []
    for s in ("synth", "trace"):
        with open(root / f"results/raw/calibration_{s}.csv") as f:
            data = list(csv.DictReader(f))
        ids = {c: i for i, c in enumerate(sorted({r["cluster"] for r in data}))}
        w = weights(len(ids))
        m = np.zeros((10, len(ids), 3))
        for r in data:
            m[int(r["bin"]), ids[r["cluster"]]] += [float(r["n"]), float(r["predicted"]), float(r["observed"])]
        for b, x in [*enumerate(m), ("all", m.sum(0))]:
            n, p, o = x.sum(0)
            t = w @ x
            t = t[t[:, 0] > 0]
            rows.append([s, b, int(n), float(p / n), float(o / n), *ci(t[:, 2] / t[:, 0])])
    write("calibration", ["set", "bin", "forecasts", "predicted", "observed", "ci_lo", "ci_hi"], rows)


if __name__ == "__main__":
    parts = ("main", "unlocked", "exact", "ablation", "swapprior", "noprior", "trace_settings", "realpools_synth")
    with ProcessPoolExecutor(6) as pool:
        jobs = [pool.submit(f) for f in (frontier, primary, k_sweep, sessions, regret, calibration)]
        jobs += [pool.submit(overviews, p) for p in parts]
        for j in jobs:
            j.result()
