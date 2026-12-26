"""Turn integration/logs into integration/results/*.csv and fill the tables of integration/README.md."""
import csv
import gzip
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "integration"
TREES = {"main": "`main`", "pr9261": "`main` + #9261", "branch": "`main` + this option", "combined": "`main` + #9261 + this option"}
CASES = {"workflow_role": "workflow, role model", "workflow_final_model": "workflow, final model", "fusion_quorum": "Fusion quorum",
         "paused_workflow": "paused workflow", "paused_dynamic_workflow": "paused dynamic workflow"}
RUNS = {"branch": "`main` + this option", "combined": "+ #9261", "combined-fixed": "+ #9261 with its fix", "combined-nolearning": "+ #9261, session learning off"}
readme = (ROOT / "README.md").read_text()


def write(name, rows):
    with open(ROOT / "results" / name, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerows(rows)


def fill(name, head, rows):
    global readme
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join(["---"] + ["---:"] * (len(head) - 1)) + " |"] + ["| " + " | ".join(map(str, r)) + " |" for r in rows]
    readme, n = re.subn(rf"(<!-- {name} -->\n).*?(<!-- end -->)", lambda m: m[1] + "\n".join(lines) + "\n" + m[2], readme, flags=re.S)
    assert n == 1, name


suites, failed = [], {}
for tree, label in TREES.items():
    lines = gzip.open(ROOT / f"logs/suite-{tree}.txt.gz", "rt").read().splitlines()
    assert not any(x.startswith("panic") for x in lines), tree
    seen = {x.split()[2]: x.split()[1].rstrip(":") for x in lines}
    assert len(seen) == len(lines), f"{tree}: a test was reported twice"
    count = [sum(v == k for v in seen.values()) for k in ("PASS", "FAIL", "SKIP")]
    failed[tree] = {k for k, v in seen.items() if v == "FAIL"}
    suites.append([label, len(seen), *count])
write("suites.csv", [["tree", "tests", "passed", "failed", "skipped"], *suites])
write("failures.csv", [["test", *TREES], *([t, *("fail" if t in failed[k] else "" for k in TREES)] for t in sorted(set.union(*failed.values())))])
fill("suites", ["Tree", "Tests", "Passed", "Failed", "Skipped"], [[r[0], *(f"{x:,}" for x in r[1:])] for r in suites])

gateway = [re.search(r"--- (\w+): TestTheOverflowRiskThroughTheGateway/(\w+)/v1/(.+)/stream=(\w+)/(\S+)", x) for x in (ROOT / "logs/gateway-branch.txt").read_text().splitlines()]
gateway = [m.groups() for m in gateway if m]
assert len(gateway) == len(set(gateway)) == 24
write("gateway.csv", [["adapter", "api", "stream", "backend_format", "result"], *sorted([*g[1:], g[0].lower()] for g in gateway)])

found = {}
for run in RUNS:
    text = (ROOT / f"logs/executors-{run}.txt").read_text()
    requests = [re.findall(r'"(\d+) narrow=(\d+) wide=(\d+) rescue=(\d+)"', x) for x in text.splitlines() if "requests: " in x]
    assert len(requests) == len(CASES)
    for case, reqs in zip(CASES, requests):
        found[case, run] = reqs
write("executors.csv", [["case", "run", "request", "status", "calls_narrow", "calls_wide", "calls_rescue"], *([c, r, i + 1, *q] for (c, r), qs in found.items() for i, q in enumerate(qs))])
fill("executors", ["Last request of", *RUNS.values()], [[label, *(found[case, run][-1][0] for run in RUNS)] for case, label in CASES.items()])

bench = {}
for m in re.finditer(r"BenchmarkDecide/(\w+?)(?:-\d+)?\s+\d+\s+([\d.]+) ns/op\s+(\d+) B/op\s+(\d+) allocs/op", (ROOT / "logs/bench-branch.txt").read_text()):
    bench.setdefault(m[1], []).append((float(m[2]), int(m[3]), int(m[4])))
fill("bench", ["Mode", "Median, µs", "Bytes", "Allocations"], [[f"`{k}`", f"{statistics.median(r[0] for r in v) / 1e3:.1f}", f"{v[0][1]:,}", v[0][2]] for k, v in bench.items()])

(ROOT / "README.md").write_text(readme)
for r in suites:
    print(*r)
for k, v in failed.items():
    print(k, sorted(v))
