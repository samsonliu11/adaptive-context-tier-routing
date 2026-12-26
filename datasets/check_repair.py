"""Test the output-token repair on pi logs, whose counts are exact.

Claude Code logs often keep the count of a stream's first chunk. The same
damage is done to pi here (the recorded count is hidden) and the repair is
compared with the truth.
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import build
from build import C

if __name__ == "__main__":
    true = est = seen = near = 0
    for m, rows in build.clean("pi", build.load("pi"), lambda m, r: m["repo"])[0]:
        t = [r[C["tokens_out"]] for r in rows]
        for r in rows:
            r[C["tokens_out"]] = 5
        e = build.repair(rows, exact=False)[1]
        for a, b in list(zip(t, e))[:-1]:
            true += a; est += b; seen += 1
            near += abs(a - b) <= max(.25 * a, 50)
    out = dict(requests=seen, true_tokens=true, repaired_tokens=est, ratio=round(est / true, 3), within_25_percent=round(near / seen, 3))
    print(json.dumps(out))
