"""Compare two results directories by content. Usage: compare.py EXPECTED ACTUAL"""
import gzip, sys
from pathlib import Path

TIMED = {"overhead.csv", "throughput.csv", "overhead_env.txt"}  # measured, never the same twice


def content(p):
    return gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()


want, got = map(Path, sys.argv[1:3])
bad = n = 0
for p in sorted(want.rglob("*")):
    if p.is_file() and p.name not in TIMED:
        q = got / p.relative_to(want)
        n += 1
        if not q.exists() or content(p) != content(q):
            bad += 1
            print("differs:" if q.exists() else "missing:", p.relative_to(want))
print(f"{n - bad} of {n} files match")
sys.exit(bad > 0)
