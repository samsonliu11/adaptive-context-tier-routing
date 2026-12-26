"""Pick each policy's parameters on the train and dev splits.

The criterion is the same for all: inference cost plus K per refused loop,
over stateless routing's, averaged over three pools and K of $0.50, $2, $10.
Writes data/tuned.json and results/tuning.csv.
"""
import csv, itertools, json, subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent
LOSSES = (.5, 2, 10)
POOLS = "R-anthropic-tok30,R-openai-maxin,S-mono"


def grid(**axes):
    return [dict(zip(axes, v)) for v in itertools.product(*axes.values())]


GRID = {
    "F-hysteresis": grid(K=(2, 4, 8), Dwell=(4, 8, 16), Low=(.5, .7, .85), Adapt=(False, True)),
    "G-rolling": grid(K=(2, 4, 8, 16, 32)),
    "H-quantile": grid(Q=(.5, .7, .8, .9, .95), Adapt=(False, True)),
    "J-utility+risk": grid(Loss=(1,), Forecast=("curve",), Span=(1, 2, 4)),
    "K-confident": grid(Loss=(1,), Forecast=("session",), Weight=(8, 32), Z=(.5, 1, 2)),
    "L-selective": grid(Loss=(1,), Forecast=("rich",), Gate=(True,), Span=(1, 2, 4)),
    "M-hybrid": grid(Loss=(1,), Forecast=("rich",), Whole=(True,), Gate=(True,), After=(0, 5, 10, 20, 40, 80), Z=(0, .5, 1)),
    "x-resample": grid(Loss=(1,), Q=(.25, .5, .75)),
    "x-release": grid(Loss=(1,), Weight=(8, 32)),
}

if __name__ == "__main__":
    names = {f"{p}#{i}": (p, par) for p, vs in GRID.items() for i, par in enumerate(vs)}
    (ROOT / "build/variants.json").write_text(json.dumps([dict(Policy="A-stateless", Label="base")] + [dict(Policy=p, Label=n, **par) for n, (p, par) in names.items()]))
    subprocess.run([ROOT / "bin/actr", "run", "-trace", "datasets/features/swechat.csv.gz", "-splits", "train,dev", "-restore", "-risk", "data/risk.json", "-client", "data/client.json",
                    "-pools", POOLS, "-variants", "build/variants.json", "-loss", ",".join(map(str, LOSSES)), "-by", "cluster", "-workers", "6", "-out", "build/tune.csv"], cwd=ROOT, check=True)
    cost, forced = defaultdict(float), defaultdict(float)
    with open(ROOT / "build/tune.csv") as f:
        for r in csv.DictReader(f):
            k = r["pool"], r["label"]
            cost[k] += float(r["cost"]); forced[k] += float(r["forced"])
    rows, best = [], {}
    for n, (p, par) in names.items():
        ratios = []
        for pool in POOLS.split(","):
            for l in LOSSES:
                k = (pool, f"{n} loss={l:g}") if "Loss" in par else (pool, n)
                ratios.append((cost[k] + l * forced[k]) / (cost[pool, "base"] + l * forced[pool, "base"]))
        s = sum(ratios) / len(ratios)
        rows.append([p, json.dumps(par), round(s, 6)] + [round(x, 5) for x in ratios])
        if p not in best or s < best[p][0]:
            best[p] = s, par
    with open(ROOT / "results/tuning.csv", "w") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["policy", "parameters", "criterion"] + [f"{p} K={l:g}" for p in POOLS.split(",") for l in LOSSES])
        w.writerows(rows)
    (ROOT / "data/tuned.json").write_text(json.dumps({p: par for p, (_, par) in best.items()}, indent=1) + "\n")
    for p, (s, par) in best.items():
        print(f"{p:16} {s:.4f} {par}")
