"""Exploratory tables added after the held-out results were known. No multiplicity correction."""
import math
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import analyze as a


def ratio(x, y, k):
    w = a.weights(len(x))
    j, base = a.objective(x, k), a.objective(y, k)
    return [float(j.sum() / base.sum()), *a.ci((w @ j) / (w @ base))]


def state():
    rows = []
    for s, cell in a.CELLS:
        d = a.load(f"posthoc_state_{s}")[cell]
        for loss in (.5, 1., 2.):
            full, prior = (a.matrix(d, f"{a.W} [loss={loss:g}, {n}]", a.F) for n in ("session loops", "prior only"))
            rows.append([f"{s} {cell}", loss, full[:, 0].sum(), 1000 * full[:, 1].sum() / full[:, 2].sum(),
                         prior[:, 0].sum(), 1000 * prior[:, 1].sum() / prior[:, 2].sum(), *ratio(prior, full, loss)])
    a.write("posthoc_state", ["cell", "loss_usd", "cost_loops", "forced_per_1k_loops", "cost_prior", "forced_per_1k_prior",
                              "J_prior_vs_loops", "ci_lo", "ci_hi"], rows)


def objective():
    """Every policy's objective at K = 0.5 against W and against stateless."""
    rows = []
    for s, cell in a.CELLS:
        d = a.load(f"main_{s}")[cell]
        w0, w = a.matrix(d, a.S, a.F), a.matrix(d, a.W, a.F)
        for p in sorted(d):
            m = a.matrix(d, p, a.F)
            rows.append([f"{s} {cell}", p, float(a.objective(m).sum()), *ratio(m, w, a.K), *ratio(m, w0, a.K)])
    a.write("posthoc_objective", ["cell", "policy", "J_usd", "vs_W", "vs_W_lo", "vs_W_hi", "vs_stateless", "vs_stateless_lo", "vs_stateless_hi"], rows)


def pools():
    """The primary comparisons on the corrected real pools."""
    rows = []
    for cell, ps in a.load("posthoc_pools_trace").items():
        m = {p: a.matrix(ps, p, a.F) for p in ps}
        w = a.weights(len(m[a.A]))
        for p in (a.S, a.A, a.V, "H-voc", a.W, a.I):
            x = m[p]
            cost = [float(x[:, 0].sum() / m[a.A][:, 0].sum()), *a.ci((w @ x[:, 0]) / (w @ m[a.A][:, 0]))]
            d = 1000 * (w @ x[:, 1] - w @ m[a.A][:, 1]) / (w @ x[:, 2])
            forced = [1000 * (x[:, 1].sum() - m[a.A][:, 1].sum()) / x[:, 2].sum(), *a.ci(d)]
            # K at which p and stateless cost the same.
            s0 = m[a.S]
            saved = s0[:, 1].sum() - x[:, 1].sum()
            even = float((x[:, 0].sum() - s0[:, 0].sum()) / saved) if saved > 0 else math.nan
            rows.append([cell, p, x[:, 0].sum(), 1000 * x[:, 1].sum() / x[:, 2].sum(), *cost, *forced, *ratio(x, s0, a.K), even])
    a.write("posthoc_pools", ["cell", "policy", "cost_usd", "forced_per_1k", "cost_vs_A", "cost_lo", "cost_hi", "forced_minus_A", "forced_lo", "forced_hi",
                              "J_vs_stateless", "J_lo", "J_hi", "break_even_K_usd"], rows)


def equal_protection():
    """What a policy family costs at A's own rate of forced compactions, read off the straight lines between its settings."""
    rows = []
    for s, cell in a.CELLS:
        d = a.load(f"frontier_{s}")[cell]
        base = a.matrix(d, a.A, a.F)
        w = np.vstack([np.ones(len(base)), a.weights(len(base))])
        rate, cost = 1000 * (w @ base[:, 1]) / (w @ base[:, 2]), w @ base[:, 0]
        for family in (a.W, a.I, "G-quantile"):
            ms = [a.matrix(d, p, a.F) for p in d if p.startswith(family)] + [a.matrix(d, a.S, a.F)]
            x = np.array([1000 * (w @ m[:, 1]) / (w @ m[:, 2]) for m in ms]).T
            y = np.array([w @ m[:, 0] for m in ms]).T
            r = np.empty(len(w))
            for i in range(len(w)):
                o = np.argsort(x[i])
                r[i] = np.interp(rate[i], x[i][o], y[i][o], left=np.nan) / cost[i]
            lost = float(np.isnan(r[1:]).mean())
            rows.append([f"{s} {cell}", family, float(rate[0]), float(r[0]), *(a.ci(r[1:]) if lost < .01 else (math.nan, math.nan)), lost])
    a.write("posthoc_equal_protection", ["cell", "family", "forced_per_1k_of_A", "cost_vs_A", "ci_lo", "ci_hi", "share_of_resamples_out_of_reach"], rows)


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        for job in [pool.submit(f) for f in (state, objective, pools, equal_protection)]:
            job.result()
