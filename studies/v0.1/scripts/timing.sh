#!/bin/bash
# Time decisions RUNS times and keep the best of each cell: other work on the machine only ever slows a run down.
set -euo pipefail
cd "$(dirname "$0")/.."
runs="${RUNS:-3}"; tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
args="-tuned data/tuned.json -prior data/prior_synth.json"
: > "$tmp/load"
for i in $(seq "$runs"); do
  uptime | sed 's/.*averages*: *//' | awk '{print $1}' | tr -d , >> "$tmp/load"
  bin/actr overhead $args > "$tmp/overhead$i.csv" 2> "$tmp/env"
  bin/actr throughput $args > "$tmp/throughput$i.csv"
done
"${PYTHON:-python3}" - "$tmp" "$runs" <<'P'
import csv, sys
tmp, runs = sys.argv[1], int(sys.argv[2])
for name, keys, pick in (("overhead", 2, min), ("throughput", 3, max)):
    tables = [list(csv.reader(open(f"{tmp}/{name}{i}.csv"))) for i in range(1, runs + 1)]
    with open(f"results/{name}.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(tables[0][0])
        for rows in zip(*(t[1:] for t in tables)):
            assert len({tuple(r[:keys]) for r in rows}) == 1
            w.writerow([*rows[0][:keys], *(pick(c, key=float) for c in zip(*(r[keys:] for r in rows)))])
load = open(f"{tmp}/load").read().split()
open("results/overhead_env.txt", "w").write(
    f"{open(f'{tmp}/env').read().strip()}\nbest of {runs} runs; one-minute load average before each: {', '.join(load)}\n")
P
