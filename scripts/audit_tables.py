"""Recompute the values printed in the English report's tables from the raw rows, with code of its own.

Covers Tables 4 to 13 and the measured wait. Point values must agree to the last printed digit. Interval ends come from
another random generator and may differ by 12% of the interval's width. Needs numpy. Usage: audit_tables.py
"""
import csv
import gzip
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parent.parent; rng = np.random.default_rng(7)
text = (R / "report/report.en.md").read_text()
A, B, H, I, J, M, O = "A-stateless", "B-widest", "H-quantile", "I-utility", "J-utility+risk", "M-hybrid", "O-netloss"
POOL = {"Haiku 4.5 / Sonnet 5.6": "R-anthropic-tok30", "GPT-5.4 mini / GPT-5.4": "R-openai-maxin", "S-mono": "S-mono"}
def table(n):
    m = re.search(rf"\n\*Table {n}\. [^\n]*\n\n((?:\|.*\n)+)", text); L = [[c.strip() for c in l.strip().strip("|").split("|")] for l in m[1].splitlines() if l.strip()]
    return L[0], L[2:]
num = lambda s: float(s.replace("−", "-").replace("%", "").replace("$", "").replace(",", "").replace("×", "").replace("K", "").replace("*", ""))
cells = lambda s: [num(x) for x in re.findall(r"[+−-]?\$?\d[\d,]*\.?\d*", s)]
good = bad = 0
def eq(what, mine, printed, tol):
    global good, bad
    if abs(mine - printed) <= tol + 1e-9: good += 1
    else: bad += 1; print("  MISMATCH", what, "mine", round(mine, 4), "printed", printed)
cache = {}
def rows(f, scen=None):
    k = f, str(scen)
    if k not in cache:
        d = defaultdict(lambda: defaultdict(lambda: np.zeros(2)))
        for r in csv.DictReader(gzip.open(R / f"evidence/{f}.csv.gz", "rt")):
            if scen and r["scenario"] not in scen: continue
            d[r["pool"], r["policy"], r["label"]][r["cluster"]] += (float(r["cost"]), int(r["forced"]))
        cache[k] = d
    return cache[k]
W = {}
def ratio(d, a, b, k, la=None, lb=None):
    def get(p, l):
        if l is None: l = f"loss={k:g}" if (*p, f"loss={k:g}") in d else ""
        return d[(*p, l)]
    x, y = get(a, la), get(b, lb); cs = sorted(set(x) | set(y)); n = len(cs)
    u, v = (np.array([z[c][0] + k * z[c][1] if c in z else 0 for c in cs]) for z in (x, y))
    if n not in W: W[n] = rng.multinomial(n, np.full(n, 1 / n), 6000).astype(float)
    q = W[n] @ u / (W[n] @ v) - 1
    return 100 * (u.sum() / v.sum() - 1), *(100 * np.quantile(q, [.025, .975]))
def ci(what, mine, printed):
    eq(what, mine[0], printed[0], .051)
    if len(printed) == 3:
        for i in (1, 2): eq(what + " interval", mine[i], printed[i], max(.15, .12 * (mine[2] - mine[1])))
main = rows("heldout-rows/main")
for r in table(5)[1]:
    p, k = POOL[r[0]], num(r[1])
    for c, pol in ((2, B), (3, I), (4, J)): eq(f"T5 {p} {k} {pol}", ratio(main, (p, pol), (p, A), k)[0], num(r[c]), .051)
    ci(f"T5 {p} {k} M", ratio(main, (p, M), (p, A), k), cells(r[5]))
G = [0, .01, .05, .1, .17, .25, .5, 1, 2, 5, 10, 25, 50, 100]
for r in table(6)[1]:
    p = POOL[r[0]]
    for c, pol in ((1, B), (2, H), (3, J), (4, M)):
        d = []
        for k in G:
            l = f"loss={k:g}" if (p, pol, f"loss={k:g}") in main else ""
            s = lambda z: sum(v[0] + k * v[1] for v in z.values()); d.append(s(main[p, pol, l]) - s(main[p, A, ""]))
        i = max(i for i in range(len(G)) if d[i] >= 0); x = G[i] + (G[i + 1] - G[i]) * d[i] / (d[i] - d[i + 1]); eq(f"T6 {p} {pol}", x, cells(r[c])[0], .0051)
        if pol == M: eq("T6 multiple", x / .1713, num(r[5]), 1); eq("T6 wage", x / 86 * 3600, num(r[6].replace("$", "")), .012 * num(r[6].replace("$", "")))
for r in table(7)[1]:
    p, k = POOL[r[0]], num(r[1]); ci(f"T7 {p} {k}", ratio(main, (p, M), (p, J), k), cells(r[2]))
for r in table(8)[1]:
    d, p = rows(f"followup-rows/{r[0].strip('`')}"), POOL[r[1]]
    for c, k in zip(r[2:], (.17, 2, 5, 10)): ci(f"T8 {r[0]} {p} {k}", ratio(d, (p, O), (p, A), k), cells(c))
for r in table(9)[1]:
    s, p = r[0].strip("`"), POOL[r[1]]; d = rows("heldout-rows/early", (s,)) if "test" in s else rows(f"heldout-rows/{s}")
    for c, k in zip(r[2:], (.17, 2, 10)): ci(f"T9 {s} {p} {k}", ratio(d, (p, M), (p, A), k), cells(c))
for r in table(10)[1]:
    s = r[0].strip("`"); d = rows(f"heldout-rows/{s}"); d = {k: v for k, v in d.items() if k[0] == "S-mono"}; k = num(r[1])
    for c, pol in zip(r[2:], (B, J, M)): ci(f"T10 {s} {k} {pol}", ratio(d, ("S-mono", pol), ("S-mono", A), k), cells(c))
V = ["no overflow term", "added term, curve", "added term, logistic", "ablation-curve", "ablation-nosession", "interval, z=1", "10 requests after the loop", "40 requests after the loop", "margin $0.10", "gate off"]
P3 = [(p, k) for p in ("R-anthropic-tok30", "R-openai-maxin", "S-mono") for k in (2, 10)]
ab = rows("heldout-rows/ablation")
for r, v in zip(table(12)[1], V):
    for c, (p, k) in zip(r[1:], P3):
        base = sum(z[0] + k * z[1] for z in ab[p, M, f"M loss={k}"].values())
        if v.startswith("ablation-"): z = rows(f"heldout-rows/{v}")[p, M, f"loss={k}"]
        else: z = next(x for q, x in ab.items() if q[0] == p and q[2] in (v, f"{v} loss={k}"))
        eq(f"T12 {v} {p} {k}", 100 * (sum(q[0] + k * q[1] for q in z.values()) / base - 1), num(c), .051)
S = ["reserve-0", "reserve-8000", "reserve-64000", "reserve-128000", "unlocked", "recorded", "keep", "exact", "client-v01"]
for r, v in zip(table(13)[1], S):
    for c, (p, k) in zip(r[1:], [(p, k) for p in ("R-anthropic-tok30", "R-openai-maxin", "S-mono") for k in (.5, 10)]):
        eq(f"T13 {v} {p} {k}", ratio(rows(f"heldout-rows/{v}"), (p, M), (p, A), k)[0], num(c), .051)
# Table 4: both forecasts scored again, one loop start and window at a time.
risk = json.loads((R / "data/risk.json").read_text()); T, C = np.array(risk["tail"]), risk["coef"]
def curve(room):
    x = 2 * np.log2(np.maximum(room, 512) / 512); v = np.interp(x, np.arange(len(T)), T); return np.where(room < 512, 1 - room / 512 * (1 - T[0]), v)
lo = lambda p: np.log(np.clip(p, 1e-5, 1 - 1e-5) / (1 - np.clip(p, 1e-5, 1 - 1e-5))); g2 = lambda x: np.log2(1 + np.maximum(x, 0) / 1024)
def ece(q, y): o = np.argsort(q, kind="stable"); return sum(abs(q[b].mean() - y[b].mean()) * len(b) for b in np.array_split(o, 10)) / len(q)
starts = defaultdict(list)
for f in ("swechat", "pi", "agentlogs"):
    for r in csv.DictReader(gzip.open(R / f"evidence/heldout-rows/starts-{f}.csv.gz", "rt")): starts[r["split"] if f == "swechat" else f].append([int(r[k]) for k in ("est", "added", "growth", *(f"g{i}" for i in range(1, 9)))])
for r in table(4)[1]:
    a = np.array(starts[r[0].strip("`")]); Q, L, Y = [], [], []
    for w in (65536, 131072, 200000, 262144, 304000, 400000):
        room = w - 32000 - a[:, 0]; k = room >= 0; b, x = a[k], room[k]; g = b[:, 3:]; has = g >= 0; n = has.sum(1); c = curve(x)
        own = (8 * c + (has & (g > x[:, None])).sum(1)) / (8 + n)
        z = C[0] + C[1] * lo(c) + C[2] * lo(own) + C[3] * (g2(g) * has).sum(1) / (n + 2) + C[4] * np.where(n > 0, g2(g[:, 0]), 0) + C[5] * n / 8 + C[6] * (np.log2(1 + b[:, 0] / 1024) - 6) + C[7] * g2(b[:, 1])
        Q.append(c); L.append(1 / (1 + np.exp(-z))); Y.append(b[:, 2] > x)
    q, l, y = map(np.concatenate, (Q, L, Y)); s = "T4 " + r[0]
    eq(s + " n", len(y), num(r[1]), 0); eq(s + " rate", 100 * y.mean(), num(r[2]), .051); eq(s + " curve", ((q - y) ** 2).mean(), num(r[3]), 6e-5); eq(s + " logistic", ((l - y) ** 2).mean(), num(r[4]), 6e-5)
    eq(s + " diff", ((l - y) ** 2).mean() - ((q - y) ** 2).mean(), cells(r[5])[0], 6e-5); eq(s + " ece c", ece(q, y), num(r[7]), 2e-4); eq(s + " ece l", ece(l, y), num(r[8]), 2e-4)
# Table 3: number and waits of the compactions.
ev = [e for e in csv.DictReader(open(R / "datasets/events.csv")) if e["dataset"] == "swechat" and e["split"] in ("train", "dev") and e["kind"] == "compact"]
w = [float(e["wait"]) for e in ev if e["why"] == e["loop"] == "1" and e["wait"]]; ok = [x for x in w if 0 <= x <= 600]
print(f"waits inside a loop: {len(w)}, kept {len(ok)}, mean {np.mean(ok):.1f}, median {np.median(ok):.0f}, with long ones {np.mean([x for x in w if x >= 0]):.0f}, cost ${.002 * np.mean(ok):.3f}")
eq("T3 wait", np.mean(ok), 86, .5); eq("K", .002 * np.mean(ok), .17, .005)
# Table 11: the logs counted again.
for name, r in zip(("main", "pr9261", "branch", "combined"), table(11)[1]):
    t = gzip.open(R / f"integration/logs/suite-{name}.txt.gz", "rt").read(); c = {k: len(re.findall(rf"^--- {k}: ", t, re.M)) for k in ("PASS", "FAIL", "SKIP")}
    for v, p in zip((sum(c.values()), c["PASS"], c["FAIL"], c["SKIP"]), r[1:]): eq(f"T11 {name}", v, num(p), 0)
print("printed values recomputed:", good + bad, "agree", good, "differ", bad)
sys.exit(bad > 0)
