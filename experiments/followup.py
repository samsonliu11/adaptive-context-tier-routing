"""Confirmation and post-hoc tables for O-netloss. Usage: followup.py ROWS_DIR OUT_DIR"""
import sys
from pathlib import Path

import analyze as A

KS = [.17, .5, 1, 2, 5, 10]
CLAUDE, GPT, MONO = A.PRIMARY

if __name__ == "__main__":
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    t = A.Table(src / "unused.csv")
    rows = []
    for name, pool, k in (("F1", CLAUDE, 2), ("F1", GPT, 10), ("F2", CLAUDE, 10), ("F2", MONO, 2), ("F2", MONO, 10)):
        rows.append([name, "J-utility+risk", pool, k, *map(float, t.ratio(t.j(pool, "O-netloss", k), t.j(pool, "J-utility+risk", k)))])
    for r, p in zip(rows, A.holm([r[-1] for r in rows])):
        r.append(float(p))
    for pool in (CLAUDE, GPT):
        for k in KS:
            rows.append(["F3", "A-stateless", pool, k, *map(float, t.ratio(t.j(pool, "O-netloss", k), t.j(pool, "A-stateless", k))), ""])
    A.write(out / "followup_tests.csv", ["test", "O_against", "pool", "K", "J_ratio_minus_1", "low", "high", "p", "p_holm"], rows)
    rows = []
    for f, name, pick in (("unused", "unused", None), ("synthetic", "synthetic: all S-mono scenarios", lambda s: s not in ("15-expensive-wide", "16-wide-cheaper")), ("test", "test (post-hoc)", None),
                          ("early", "test-early (post-hoc)", lambda s: s == "test-early"), ("early", "test-later (post-hoc)", lambda s: s == "test-later"), ("pi", "pi (post-hoc)", None), ("agentlogs", "agentlogs (post-hoc)", None)):
        rows += A.policies(A.Table(src / f"{f}.csv", pick), name, KS)
    A.write(out / "followup_policies.csv", A.POLICY_HEAD, rows)
