"""Recompute the headline results from the raw rows with code that shares nothing with experiments/. Standard library only."""
import csv
import gzip
import json
import random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
A, M = "A-stateless", "M-hybrid"
GRID = (0, .01, .05, .1, .17, .25, .5, 1, 2, 5, 10, 25, 50, 100)
numbers = json.loads((ROOT / "report/numbers.json").read_text())["numbers"]


def rows(path):
    with (gzip.open(ROOT / path, "rt") if path.endswith(".gz") else open(ROOT / path)) as f:
        yield from csv.DictReader(f)


# J on every recorded held-out set, from cost and refusals per repository group.
groups, violations, checked = defaultdict(lambda: defaultdict(lambda: [0., 0])), 0, 0
for name in ("main", "early", "pi", "agentlogs"):
    for r in rows(f"evidence/heldout-rows/{name}.csv.gz"):
        cell = groups[r["scenario"] if name in ("main", "early") else name, r["pool"], r["policy"], r["label"]][r["cluster"]]
        cell[0] += float(r["cost"])
        cell[1] += int(r["forced"]) + int(r["failed"])
        violations += int(r["violations"])


def cell(data, pool, policy, k):
    for label in (f"loss={k:g}", ""):  # policies without a loss have no label
        if (data, pool, policy, label) in groups:
            return groups[data, pool, policy, label]
    raise KeyError((data, pool, policy, k))


def j(data, pool, policy, k):
    return sum(c + k * n for c, n in cell(data, pool, policy, k).values())


for r in rows("results/heldout/policies.csv"):
    k = float(r["K"])
    if k in GRID:
        got = j(r["data"], r["pool"], r["policy"], k) / j(r["data"], r["pool"], A, k) - 1
        assert abs(got - float(r["J_vs_A"])) <= 1e-5 * (1 + abs(got)), (r["data"], r["pool"], r["policy"], k, got, r["J_vs_A"])
        checked += 1
assert violations == 0
print(f"J against stateless routing: {checked} cells agree; no hard constraint broken")

# Break-even of M: the published value lies between the two losses where the sign changes.
for short, pool in (("cl", "R-anthropic-tok30"), ("gp", "R-openai-maxin"), ("sm", "S-mono")):
    worse = max(k for k in GRID if j("test", pool, M, k) > j("test", pool, A, k))
    better = min(k for k in GRID if k > worse)
    value = numbers[f"be.{short}.M"]["value"]
    assert worse <= value <= better, (pool, worse, value, better)
    print(f"break-even of M on {pool}: between ${worse:g} and ${better:g}, published ${value:.2f}")

# One bootstrap interval with another random generator.
random.seed(1)
a, m = cell("test", "R-anthropic-tok30", A, 10), cell("test", "R-anthropic-tok30", M, 10)
draws = []
for _ in range(4000):
    pick = random.choices(sorted(a), k=len(a))
    draws.append(sum(m[c][0] + 10 * m[c][1] for c in pick) / sum(a[c][0] + 10 * a[c][1] for c in pick) - 1)
draws.sort()
low, high = numbers["m.cl.10.ci"]["value"]
assert abs(draws[100] - low) < .02 and abs(draws[3899] - high) < .02
print(f"M at $10 on Claude prices: [{draws[100]:.1%}, {draws[3899]:.1%}], published [{low:.1%}, {high:.1%}]")

# Totals of the datasets.
manifest = json.loads((ROOT / "datasets/manifest.json").read_text())["sets"]
for name in ("swechat", "pi", "agentlogs"):
    n, tokens, sessions = 0, 0, set()
    for r in rows(f"datasets/features/{name}.csv.gz"):
        n, tokens = n + 1, tokens + int(float(r["tokens_in"]))
        sessions.add(r["session"])
    want = manifest[name]["all"]
    assert (n, tokens, len(sessions)) == (want["requests"], want["tokens_in"], want["sessions"]), name
    print(f"{name}: {len(sessions):,} sessions, {n:,} requests, {tokens:,} input tokens")
