"""Pick each policy's parameters on development data only.

Every cell (a synthetic scenario, or the trace under one pool) scores a
configuration by the log of its objective over the stateless policy's; the
synthetic and trace halves weigh the same.
"""
import csv, itertools, json, math, subprocess, sys
from collections import defaultdict
from pathlib import Path

K = 0.5
root = Path(__file__).resolve().parent.parent
work = Path(sys.argv[1])
grid = {
    "E-hysteresis": [dict(Low=a, K=b, Dwell=c) for a, b, c in itertools.product((.5, .7, .85), (2, 4, 8), (4, 8))],
    "F-rolling": [dict(K=k) for k in (4, 8, 16)],
    "G-quantile": [dict(Q=q) for q in (.5, .7, .8, .9)],
    "H-voc": [dict(Loss=K, Q=q) for q in (.05, .1, .25, .5)],
    "W-utility+risk": [dict(Loss=K, Weight=w) for w in (4, 8, 16, 32)],
    "I-release": [dict(Loss=K, Horizon=200, Lambda=a, Weight=w, Friction=f)
                  for a, w, f in itertools.product((.25, .5, 1), (4, 8, 16, 32), (0, .02, .05))],
}
variants = [dict(Policy="0-stateless", Label="")]
variants += [dict(Policy=p, Label=json.dumps(c), **c) for p, cs in grid.items() for c in cs]
(work / "variants.json").write_text(json.dumps(variants))
runs = {
    "synth": ["-set", "synth", "-prior", "data/prior_synth.json"],
    "trace": ["-set", "trace", "-prior", "data/prior_trace.json", "-pools", "S-mono,R-anthropic,R-openai"],
}
procs = [subprocess.Popen(["bin/actr", "run", "-split", "dev", *a, "-variants", str(work / "variants.json"),
                           "-out", str(work / f"tune_{n}.csv")], cwd=root) for n, a in runs.items()]
assert not any([p.wait() for p in procs])

score = defaultdict(float)
for n in runs:
    total = defaultdict(lambda: defaultdict(float))
    with open(work / f"tune_{n}.csv") as f:
        for r in csv.DictReader(f):
            total[r["scenario"], r["pool"]][r["policy"], r["label"]] += float(r["cost"]) + K * float(r["forced"])
    for cell in total.values():
        base = cell["0-stateless", ""]
        for key, v in cell.items():
            score[key] += math.log(v / base) / len(total) / len(runs)
tuned, rows = {}, []
for p, cs in grid.items():
    ranked = sorted((score[p, json.dumps(c)], json.dumps(c)) for c in cs)
    tuned[p] = json.loads(ranked[0][1])
    rows += [(p, c, f"{s:.5f}") for s, c in ranked]
(root / "data/tuned.json").write_text(json.dumps(tuned, indent=1) + "\n")
with open(root / "results/tuning_dev.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["policy", "parameters", "mean_log_ratio_to_stateless"])
    w.writerows(rows)
for p, c in tuned.items():
    print(p, c)
