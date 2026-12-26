"""Reduce `go test -bench Decide -count N` output to medians. Usage: router_bench.py < bench.txt > results/performance/router_decide.csv"""
import re
import statistics
import sys

runs = {}
for line in sys.stdin:
    m = re.match(r"BenchmarkDecide/(\w+?)(?:-\d+)?\s+\d+\s+([\d.]+) ns/op\s+(\d+) B/op\s+(\d+) allocs/op", line)
    if m:
        runs.setdefault(m[1], []).append((float(m[2]), int(m[3]), int(m[4])))
print("mode,runs,median_ns,min_ns,max_ns,bytes,allocs")
for mode in ("disabled", "shadow", "apply"):
    ns = [r[0] for r in runs[mode]]
    assert len({r[1:] for r in runs[mode]}) == 1
    print(mode, len(ns), statistics.median(ns), min(ns), max(ns), *runs[mode][0][1:], sep=",")
