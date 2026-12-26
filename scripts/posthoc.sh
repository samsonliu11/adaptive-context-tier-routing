#!/bin/sh
# Post-hoc variants of M that count the requests after a loop; they led to O-netloss. Usage: posthoc.sh ROWS_DIR OUT_CSV
# Written later than the results in results/heldout/posthoc.csv, which it reproduces. Needs PYTHON with requirements.txt.
set -eu
cd "$(dirname "$0")/.."
rows=$1 out=$2 F=datasets/features; mkdir -p "$rows"
c="-client data/client.json -risk data/risk.json -restore -by cluster -pools R-anthropic-tok30,R-openai-maxin,S-mono -loss 0.17,0.5,2,10 -variants data/posthoc.json -workers 1"
bin/actr run -trace $F/swechat.csv.gz -splits test-early,test-later $c -out "$rows/early.csv" &
bin/actr run -trace $F/swechat.csv.gz -splits test $c -out "$rows/test.csv" &
bin/actr run -trace $F/pi.csv.gz $c -out "$rows/pi.csv" &
wait
"${PYTHON:-python3}" - "$rows" "$out" <<'PY'
import sys
sys.path.insert(0, "experiments")
import analyze as A
rows = []
for f, only in (("test", None), ("early", "test-early"), ("early", "test-later"), ("pi", None)):
    t = A.Table(f"{sys.argv[1]}/{f}.csv", (lambda s: s == only) if only else None)
    for pool in A.PRIMARY:
        for k in A.KS:
            base = t.j(pool, "A-stateless", k, "A-stateless")
            for label in ["M"] + [f"{n} requests after the loop" for n in (40, 80, 160, 320)]:
                rows.append([only or f, pool, k, label, *map(float, t.ratio(t.j(pool, "M-hybrid", k, f"{label} loss={k:g}"), base)[:3])])
A.write(sys.argv[2], ["data", "pool", "K", "variant", "J_vs_A", "low", "high"], rows)
PY
