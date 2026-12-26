"""Compare two directories of result rows. Usage: compare_rows.py OLD NEW [NEW_POLICY...]

Counts must agree exactly. Amounts are printed with nine digits and may differ by two units in the ninth.
"""
import csv
import sys
from collections import Counter
from pathlib import Path

old, new, skip = Path(sys.argv[1]), Path(sys.argv[2]), set(sys.argv[3:])
AMOUNTS = {"cost", "summary", "invalidation", "latency"}
KEY = ("scenario", "cluster", "session", "pool", "policy", "label")
for f in sorted(old.glob("*.csv")):
    g = new / f.name
    if f.read_bytes() == g.read_bytes():
        print(f"same {old.name}/{f.name}, byte for byte")
        continue
    def differs(c, x, y):
        return x != y and (c not in AMOUNTS or abs(float(x) - float(y)) > 2.1e-8 * abs(float(x)))

    a, b = ({tuple(r.get(k, "") for k in KEY): r for r in csv.DictReader(open(p))} for p in (f, g))
    extra = Counter(k[4] for k in b if k not in a)
    gone = [k for k in a if k not in b]
    diff = {k: cs for k in a if k in b and (cs := [c for c in a[k] if differs(c, a[k][c], b[k].get(c))])}
    last = sum(k in b and a[k] != b[k] for k in a) - len(diff)
    if not gone and not diff and set(extra) <= skip:
        print(f"same {old.name}/{f.name} on all {len(a)} rows, {last} of them up to the ninth digit" + (f"; {sum(extra.values())} new rows of {', '.join(extra)}" if extra else ""))
    else:
        print(f"DIFFERENT {old.name}/{f.name}: {len(diff)} of {len(a)} rows changed, {len(gone)} gone, new {dict(extra)}; policies {dict(Counter(k[4] for k in diff))}; columns {dict(Counter(c for v in diff.values() for c in v))}")
        for k in list(diff)[:3]:
            print("   ", k, {c: (a[k][c], b[k][c]) for c in diff[k]})
