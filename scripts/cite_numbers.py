"""Name every number the reports cite. Writes report/numbers.json: name -> text, value and source.

The three report sources hold {{name}} in place of numbers and {{rows:name}} in place of table bodies, so
the languages cannot disagree and each number leads back to a file. Usage: cite_numbers.py
"""
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
A, B, H, I, J, K_, L, M, O = "A-stateless", "B-widest", "H-quantile", "I-utility", "J-utility+risk", "K-confident", "L-selective", "M-hybrid", "O-netloss"
POOL = {"R-anthropic-tok30": ("cl", "Haiku 4.5 / Sonnet 5.6"), "R-openai-maxin": ("gp", "GPT-5.4 mini / GPT-5.4"), "S-mono": ("sm", "S-mono")}
KS = ("0.17", "0.5", "2", "10")


def k_usd(k):
    return f"${float(k):.2f}" if float(k) < 1 else f"${float(k):g}"



out, tables = {}, {}


def rows(name, **where):
    with open(ROOT / "results" / name) as f:
        found = [r for r in csv.DictReader(f) if all((float(r[k]) == float(v) if k == "K" else r[k] == v) for k, v in where.items())]
    return found


def one(name, **where):
    found = rows(name, **where)
    assert len(found) == 1, (name, where, len(found))
    return found[0], f"results/{name}: " + ", ".join(f"{k}={v}" for k, v in where.items())


def load(name):
    return json.loads((ROOT / name).read_text())


def put(key, text, value, source):
    assert key not in out, key
    out[key] = {"text": text, "value": value, "source": source}
    return text


def pct(x, digits=1, sign=True):
    v = round(100 * float(x), digits) + 0.0
    return (f"{v:+.{digits}f}" if sign and v else f"{abs(v):.{digits}f}" if not v else f"{v:.{digits}f}").replace("-", "−") + "%"


def usd(x, digits=2):
    return f"{'−' if float(x) < 0 else ''}${abs(float(x)):,.{digits}f}"


def span(lo, hi, f=pct):
    return f"[{f(lo)}, {f(hi)}]"


def big(n):
    return f"{int(n):,}"


def table(key, lines):
    tables[key] = ["| " + " | ".join(str(c) for c in line) + " |" for line in lines]


# --- data ----------------------------------------------------------------------------------------------------------
m = load("datasets/manifest.json")["sets"]
src = "datasets/manifest.json: sets"
names = {"swechat": "SWE-chat", "pi": "pi", "agentlogs": "AgentLogs"}
for s in names:
    for k in ("repositories", "sessions", "requests", "instructions"):
        put(f"d.{s}.{k}", big(m[s]["all"][k]), m[s]["all"][k], f"{src}.{s}.all.{k}")
    put(f"d.{s}.tokens_in", f"{m[s]['all']['tokens_in'] / 1e9:.1f}", m[s]["all"]["tokens_in"], f"{src}.{s}.all.tokens_in, billions")
for k in ("sessions", "requests", "repositories"):
    v = sum(m[s]["all"][k] for s in names)
    put(f"d.all.{k}", big(v), v, f"{src}.*.all.{k}")
put("d.all.tokens_in", f"{sum(m[s]['all']['tokens_in'] for s in names) / 1e9:.1f}", sum(m[s]["all"]["tokens_in"] for s in names), f"{src}.*.all.tokens_in, billions")
c = {s: m[s]["cleaning"] for s in names}
dash = "–"
cells = lambda k: [big(m[s]["all"][k]) if k in m[s]["all"] else dash for s in names]
tables["data"] = {
    "repositories": cells("repositories"), "sessions": cells("sessions"), "requests": cells("requests"), "instructions": cells("instructions"),
    "tokens_in": [f"{m[s]['all']['tokens_in'] / 1e9:.1f}" for s in names],
    "tokens_out": [f"{m[s]['all']['tokens_out'] / 1e6:.1f}" for s in names],
    "repaired": [f"{m[s]['all']['tokens_out_repaired'] / 1e6:.1f}" if s == "swechat" else dash for s in names],
    "compactions": [f"{m['swechat']['all']['compactions_automatic']} + {m['swechat']['all']['compactions_manual']}", str(m["pi"]["all"]["compactions_automatic"]), dash],
    "overflow": [str(m[s]["all"]["errors_overflow"]) if s != "agentlogs" else dash for s in names],
    "failed": [f"{big(m[s]['all']['failed_tool_results'])} / {big(m[s]['all']['tool_results'])}" if s != "agentlogs" else dash for s in names],
    "copied": [big(c["swechat"]["copied_requests"]), big(c["pi"]["copied_requests"] + c["pi"]["duplicate_requests"]), "0"],
    "nousage": [big(c["swechat"]["answers_without_usage"]), big(c["pi"]["answers_without_usage"]), dash]}
sp = m["swechat"]["splits"]
table("splits", [[f"`{s}`", sp[s]["groups"], big(sp[s]["sessions"]), big(sp[s]["requests"])] for s in ("train", "dev", "validation", "test", "test-early", "test-later", "unused")])
sizes = load("results/heldout/sizes.json")
held = [s for s in ("test", "test-early", "test-later", "pi", "agentlogs")]
for k in ("sessions", "requests"):
    v = sum(sizes[s][k] for s in held)
    put(f"held.{k}", big(v), v, f"results/heldout/sizes.json: {k} of the five recorded sets")
put("held.synthetic", big(sizes["synthetic"]["sessions"]), sizes["synthetic"]["sessions"], "results/heldout/sizes.json: synthetic.sessions")
put("test.groups", str(sizes["test"]["clusters"]), sizes["test"]["clusters"], "results/heldout/sizes.json: test.clusters")
put("test.requests", big(sizes["test"]["requests"]), sizes["test"]["requests"], "results/heldout/sizes.json: test.requests")

# --- compaction ----------------------------------------------------------------------------------------------------
own, base = load("results/compaction_development.json"), "results/compaction_development.json: own"
group = {"auto": "Claude Code, automatic", "loop": "Claude Code, automatic, inside a loop", "manual": "Claude Code, manual", "pi": "pi, Claude"}
for g, name in group.items():
    d = own["own"][name]
    put(f"c.{g}.n", str(d["gross"]["n"]), d["gross"]["n"], f"{base}[{name}].gross.n")
    for k in ("summary_call", "rebuild", "reread", "gross", "saved_per_request", "net"):
        put(f"c.{g}.{k}", usd(d[k]["mean"], 3 if k in ("saved_per_request", "reread") else 2), d[k]["mean"], f"{base}[{name}].{k}.mean")
        put(f"c.{g}.{k}.ci", span(d[k]["low"], d[k]["high"], usd), [d[k]["low"], d[k]["high"]], f"{base}[{name}].{k}.low, high")
    for k in ("before", "after"):
        put(f"c.{g}.{k}", f"{d[k]['mean'] / 1e3:.0f}K", d[k]["mean"], f"{base}[{name}].{k}.mean")
    for k in ("repaid_after", "requests_after"):
        put(f"c.{g}.{k}", f"{d[k]['p50']:.0f}", d[k]["p50"], f"{base}[{name}].{k}.p50")
    if d.get("wait", {}).get("n", 0) >= 100:  # pi timed 15 only
        put(f"c.{g}.wait", f"{d['wait']['mean']:.0f}", d["wait"]["mean"], f"{base}[{name}].wait.mean, seconds")
        put(f"c.{g}.wait.ci", f"[{d['wait']['low']:.0f}, {d['wait']['high']:.0f}]", [d["wait"]["low"], d["wait"]["high"]], f"{base}[{name}].wait.low, high")
v = lambda g, k: out.get(f"c.{g}.{k}", {"text": dash})["text"]
tables["compaction"] = {g: [v(g, "n"), f"{v(g, 'before')} → {v(g, 'after')}", v(g, "summary_call"), v(g, "rebuild"), v(g, "reread"), f"{v(g, 'gross')} {v(g, 'gross.ci')}", v(g, "net"), v(g, "wait")] for g in group}
wait = own["own"][group["loop"]]["wait"]["mean"]
measured = .002 * wait
put("k.measured", usd(measured), measured, "0.002 USD/s × results/compaction_development.json: wait inside a loop")
put("k.range", span(.002 * own["own"][group["loop"]]["wait"]["low"], .002 * own["own"][group["loop"]]["wait"]["high"], usd), None, "0.002 USD/s × low and high of the same wait")
put("k.wage", usd(60 / 3600 * wait), 60 / 3600 * wait, "60 USD/h × the same wait")
kept = own["own"][group["loop"]]["wait"]
with open(ROOT / "datasets/events.csv") as f:
    waits = [float(e["wait"]) for e in csv.DictReader(f) if e["dataset"] == "swechat" and e["split"] in ("train", "dev") and e["kind"] == "compact" and e["why"] == e["loop"] == "1" and e["wait"]]
long, broken = [w for w in waits if w > 600], [w for w in waits if w < 0]
left = own["own"][group["loop"]]["gross"]["n"] - kept["n"]
assert left == len(long) + len(broken)  # so every wait left out belongs to a priced compaction
full = (kept["n"] * kept["mean"] + sum(long)) / (kept["n"] + len(long))
put("c.loop.wait.p50", f"{kept['p50']:.0f}", kept["p50"], f"{base}[{group['loop']}].wait.p50")
put("c.loop.wait.left", str(left), left, "datasets/events.csv: automatic compactions inside a loop, train and dev, wait over 600 s or below 0")
put("c.loop.wait.all", f"{full:.0f}", full, f"{base}[{group['loop']}].wait with the waits over 600 s in datasets/events.csv")
put("k.all", usd(.002 * full), .002 * full, "0.002 USD/s × the same mean")
priced = own["as_if"]["claude-sonnet-5.6"]
count = sum(priced[g]["gross"]["n"] for g in priced if "inside" not in g)
put("c.events", str(count), count, "results/compaction_development.json: as_if groups, without the subset inside loops")
around = own["around"][group["auto"]]
for k in ("failed", "read_again"):
    a = around[k]
    put(f"c.{k}.before", pct(a["before"], 1, False), a["before"], f"results/compaction_development.json: around.{k}.before")
    put(f"c.{k}.after", pct(a["after"], 1, False), a["after"], f"results/compaction_development.json: around.{k}.after")
    put(f"c.{k}.ci", span(a["low"], a["high"]), [a["low"], a["high"]], f"results/compaction_development.json: around.{k}, difference")
put("c.pi.refused", str(own["overflow"]["pi"]["refusals"]), own["overflow"]["pi"]["refusals"], "results/compaction_development.json: overflow.pi.refusals")
put("c.pi.went_on", str(own["overflow"]["pi"]["compacted_and_went_on"]), own["overflow"]["pi"]["compacted_and_went_on"], "results/compaction_development.json: overflow.pi.compacted_and_went_on")

# --- forecasts -----------------------------------------------------------------------------------------------------
sets = load("results/heldout/predictors.json")["sets"]
lines = []
for s in held:
    cv, lg, bt = (sets[s][x] for x in ("curve", "logistic", "boosted trees"))
    d, lo, hi = lg["against_curve"]
    at = f"results/heldout/predictors.json: sets.{s}"
    put(f"f.{s}.curve", f"{cv['brier']:.4f}", cv["brier"], f"{at}.curve.brier")
    put(f"f.{s}.logistic", f"{lg['brier']:.4f}", lg["brier"], f"{at}.logistic.brier")
    put(f"f.{s}.ece", f"{lg['ece']:.4f}", lg["ece"], f"{at}.logistic.ece")
    f4 = lambda x: f"{x:+.4f}".replace("-", "−")
    lines.append([f"`{s}`", big(lg["n"]), pct(lg["rate"], 1, False), out[f"f.{s}.curve"]["text"], out[f"f.{s}.logistic"]["text"], f"{f4(d)} [{f4(lo)}, {f4(hi)}]", f"{bt['brier']:.4f}", f"{cv['ece']:.4f}", f"{lg['ece']:.4f}"])
    assert hi < 0
table("forecast", lines)

# --- main results --------------------------------------------------------------------------------------------------
lines = []
for pool, (short, label) in POOL.items():
    for k in KS:
        r, at = one("heldout/primary.csv", test="P1", policy=M, against=A, pool=pool, K=k)
        put(f"m.{short}.{k}", pct(r["J_ratio_minus_1"]), float(r["J_ratio_minus_1"]), at)
        put(f"m.{short}.{k}.abs", pct(abs(float(r["J_ratio_minus_1"]))).lstrip("+"), abs(float(r["J_ratio_minus_1"])), at + ", without its sign")
        put(f"m.{short}.{k}.ci", span(r["low"], r["high"]), [float(r["low"]), float(r["high"])], at)
        ph = float(r["p_holm"])
        put(f"m.{short}.{k}.p", f"{ph:.4f}" if ph < 1 else "1", ph, at + ", p_holm")
        cell = []
        for p in (B, I, J):
            q, at = one("heldout/policies.csv", data="test", pool=pool, policy=p, K=k)
            put(f"{p[0].lower()}.{short}.{k}", pct(q["J_vs_A"]), float(q["J_vs_A"]), at)
            put(f"{p[0].lower()}.{short}.{k}.ci", span(q["J_low"], q["J_high"]), [float(q["J_low"]), float(q["J_high"])], at)
            cell.append(pct(q["J_vs_A"]))
        lines.append([label, k_usd(k), *cell, f"**{pct(r['J_ratio_minus_1'])}** {span(r['low'], r['high'])}", out[f"m.{short}.{k}.p"]["text"]])
table("main", lines)
lines = []
for r in rows("heldout/primary.csv", test="P2"):
    short, label = POOL[r["pool"]]
    lines.append([label, k_usd(r["K"]), f"{pct(r['J_ratio_minus_1'])} {span(r['low'], r['high'])}", f"{float(r['p']):.3f}", f"{float(r['p_holm']):.3f}".replace("1.000", "1")])
table("mj", lines)
assert min(float(r["p_holm"]) for r in rows("heldout/primary.csv", test="P2")) >= .05

lines = []
for pool, (short, label) in POOL.items():
    row = [label]
    for p in (B, H, J, M):
        r, at = one("heldout/breakeven.csv", pool=pool, policy=p, against=A)
        put(f"be.{short}.{p[0]}", usd(r["K_usd"]), float(r["K_usd"]), at)
        put(f"be.{short}.{p[0]}.ci", span(r["low"], r["high"], usd), [float(r["low"]), float(r["high"])], at)
        row.append(f"{usd(r['K_usd'])} {span(r['low'], r['high'], usd)}")
    be = out[f"be.{short}.M"]["value"]
    put(f"be.{short}.times", f"{be / measured:.0f}", be / measured, f"break-even of M on {pool} over the measured loss")
    put(f"be.{short}.hour", f"${be / wait * 3600:,.0f}", be / wait * 3600, f"break-even of M on {pool} over the measured wait, per hour")
    lines.append(row + [f"{be / measured:.0f}×", out[f"be.{short}.hour"]["text"]])
table("breakeven", lines)

for p, key in ((A, "a"), (M, "m"), (J, "j"), (B, "b")):
    for pool, (short, _) in POOL.items():
        for k in ("2", "10"):
            r, at = one("heldout/policies.csv", data="test", pool=pool, policy=p, K=k)
            put(f"cost.{key}.{short}.{k}", f"${float(r['cost_usd']):,.0f}", float(r["cost_usd"]), at)
            put(f"ref.{key}.{short}.{k}", f"{float(r['refused_per_1000']):.2f}", float(r["refused_per_1000"]), at)
            put(f"sw.{key}.{short}.{k}", f"{float(r['switches_per_1000']):.2f}", float(r["switches_per_1000"]), at)
violations = sum(float(r["violations"]) for f in ("heldout/policies.csv", "heldout/synthetic.csv", "heldout/sensitivity.csv", "followup/followup_policies.csv") for r in rows(f))
put("violations", f"{violations:.0f}", violations, "sum of the violations columns of policies, synthetic, sensitivity and followup_policies")

small = [r for r in rows("heldout/policies.csv", K=".17") if "*" not in r["policy"]]
assert all(float(r["J_high"]) >= 0 for r in small if r["pool"].startswith("R-"))  # nothing measurably better at list prices
best = min(small, key=lambda r: float(r["J_vs_A"]))
assert (best["data"], best["pool"], best["policy"]) == ("agentlogs", "S-mono", B)
put("small.cells", str(len(small)), len(small), "results/heldout/policies.csv: rows at K=0.17 without the foresight policies")
put("small.best", pct(abs(float(best["J_vs_A"]))).lstrip("+"), float(best["J_vs_A"]), "results/heldout/policies.csv: lowest J_vs_A at K=0.17: B-widest, agentlogs, S-mono")

lines = []
for data in ("test-early", "test-later", "pi", "agentlogs"):
    for pool, (short, label) in POOL.items():
        cell = []
        for k in ("0.17", "2", "10"):
            r, at = one("heldout/policies.csv", data=data, pool=pool, policy=M, K=k)
            put(f"t.{data}.{short}.{k}", pct(r["J_vs_A"]), float(r["J_vs_A"]), at)
            cell.append(f"{pct(r['J_vs_A'])} {span(r['J_low'], r['J_high'])}")
        lines.append([f"`{data}`", label, *cell])
table("transfer", lines)
now = [float(r["J_vs_A"]) for r in rows("heldout/policies.csv", pool="R-anthropic-now", policy=M)]
assert now and max(map(abs, now)) == 0
put("now.max", "0.0%", 0, "results/heldout/policies.csv: largest |J_vs_A| of M on R-anthropic-now, all data")

# --- follow-up -----------------------------------------------------------------------------------------------------
prices = {"R-anthropic-tok30": [(200_000, 1.25, .10, 5, 0, 1, 1), (769_231, 3.25, .13, 13, 0, 1, 1)],
          "R-openai-maxin": [(304_000, .75, .075, 4.5, 0, 1, 1), (954_000, 2.5, .25, 15, 272_000, 2, 1.5)],
          "S-mono": [(w, 1.25 * p, .1 * p, 5 * p, 0, 1, 1) for w, p in ((32_768, .1), (131_072, .3), (262_144, .8), (1_048_576, 2))]}


def cheapest(pool, size, reserve):
    best = math.inf
    for w, write, read, o, thresh, mi, mo in prices[pool]:
        if size + reserve <= w:
            mi, mo = (mi, mo) if thresh and size > thresh else (1, 1)
            best = min(best, (mi * ((size - 1500) * read + 1500 * write) + mo * 600 * o) / 1e6)
    return best


client = load("data/client.json")
for pool, (short, _) in POOL.items():
    relief = [70 * (cheapest(pool, w[0] - 32_000 + 1, 32_000) - cheapest(pool, client["static"] + client["summary"], 32_000)) for w in prices[pool][:-1]]
    put(f"relief.{short}", usd(min(r for r in relief if r > 0)), relief, f"70 × price difference per request, prices of {pool} in simulator/pools.go, 32,000 reserve")
for pool, limit in (("R-anthropic-tok30", 1), ("R-openai-maxin", 10)):  # below the relief O is I, whatever the data
    for r in rows("followup/followup_policies.csv", pool=pool, policy=O):
        if float(r["K"]) <= limit:
            q, _ = one("followup/followup_policies.csv", pool=pool, policy=I, data=r["data"], K=r["K"])
            assert q["cost_usd"] == r["cost_usd"] and q["refused_per_1000"] == r["refused_per_1000"], (pool, r["data"], r["K"])
lines = []
for data in ("unused", "test (post-hoc)", "pi (post-hoc)", "agentlogs (post-hoc)"):
    for pool, (short, label) in POOL.items():
        cell = []
        for k in ("0.17", "2", "5", "10"):
            r, at = one("followup/followup_policies.csv", data=data, pool=pool, policy=O, K=k)
            if data == "unused":
                put(f"o.{short}.{k}", pct(r["J_vs_A"]), float(r["J_vs_A"]), at)
                put(f"o.{short}.{k}.ci", span(r["J_low"], r["J_high"]), [float(r["J_low"]), float(r["J_high"])], at)
            cell.append(f"{pct(r['J_vs_A'])} {span(r['J_low'], r['J_high'])}")
        lines.append([f"`{data.split()[0]}`", label, *cell])
table("follow", lines)
real = [(float(r["J_vs_A"]), r) for r in rows("followup/followup_policies.csv", policy=O, data="unused") if r["pool"] != "S-mono"]
put("o.worst", pct(max(real, key=lambda x: x[0])[0], 2, False), max(real, key=lambda x: x[0])[0], "results/followup/followup_policies.csv: unused, O-netloss, largest J_vs_A on the two real pools")
mono = [r for r in rows("followup/followup_policies.csv", policy=O, pool="S-mono", K=".17") if float(r["J_low"]) > 0]
assert len(mono) == 5 and not any(r["data"].startswith("synthetic") for r in mono)  # of six recorded sets
worst = max(mono, key=lambda r: float(r["J_vs_A"]))
put("o.mono", pct(float(worst["J_vs_A"])).lstrip("+"), float(worst["J_vs_A"]), f"results/followup/followup_policies.csv: {worst['data']}, S-mono, K=0.17, O-netloss, largest J_vs_A")
rest = [(float(r["J_vs_A"]), r) for r in rows("followup/followup_policies.csv", policy=O) if r["pool"] in ("R-anthropic-tok30", "R-openai-maxin") and "post-hoc" in r["data"]]
top = max(rest, key=lambda x: x[0])
assert top[1]["data"].startswith("agentlogs") and float(top[1]["K"]) == 5 and float(top[1]["J_low"]) < 0
put("o.agent", pct(top[0]), top[0], "results/followup/followup_policies.csv: agentlogs, R-anthropic-tok30, K=5, O-netloss")
r, at = one("followup/followup_tests.csv", test="F1", pool="R-openai-maxin")
put("f1.gp", pct(float(r["J_ratio_minus_1"])), float(r["J_ratio_minus_1"]), at)
highs = [float(r["high"]) for r in rows("followup/followup_tests.csv", test="F2")]
assert len(highs) == 3 and max(highs) < .05  # the plan's condition for F2
put("f2.high", pct(max(highs)), max(highs), "results/followup/followup_tests.csv: test=F2, largest upper end")
p3 = rows("heldout/primary.csv", test="P3")
small = [abs(float(r["J_ratio_minus_1"])) for r in p3 if r["pool"].startswith("R-") and float(r["K"]) <= .5]
put("p3.small", pct(max(small), 2, False), max(small), "results/heldout/primary.csv: test=P3, list-price pools, K up to 0.50, largest absolute difference")
sure = {(r["pool"], r["K"]): r for r in p3 if float(r["p_holm"]) < .05}
assert set(sure) == {("R-anthropic-tok30", "10"), ("S-mono", "2"), ("S-mono", "10")}
for (pool, k), r in sure.items():
    put(f"p3.{POOL[pool][0]}.{k}", pct(float(r["J_ratio_minus_1"])), float(r["J_ratio_minus_1"]), f"results/heldout/primary.csv: test=P3, pool={pool}, K={k}")
r, at = one("followup/followup_tests.csv", test="F1", pool="R-anthropic-tok30")
put("f1", pct(r["J_ratio_minus_1"]), float(r["J_ratio_minus_1"]), at)
put("f1.ci", span(r["low"], r["high"]), [float(r["low"]), float(r["high"])], at)
r, at = one("followup/followup_tests.csv", test="F2", pool="R-anthropic-tok30")
put("f2", pct(r["J_ratio_minus_1"]), float(r["J_ratio_minus_1"]), at)
put("f2.ci", span(r["low"], r["high"]), [float(r["low"]), float(r["high"])], at)

# --- ablation, sensitivity, synthetic, regret, adversary -----------------------------------------------------------
variants = ["no overflow term", "added term, curve", "added term, logistic", "forecast from the curve only", "forecast without the session's past", "interval, z=1", "10 requests after the loop", "40 requests after the loop", "margin $0.10", "gate off"]
lines = {}
for x in variants:
    cell = []
    for pool in POOL:
        for k in ("2", "10"):
            r, at = one("heldout/ablation.csv", pool=pool, variant=x, K=k)
            star = "" if float(r["low"]) <= 0 <= float(r["high"]) else "*"
            cell.append(pct(r["J_vs_M"]) + star)
    lines[x] = cell
tables["ablation"] = lines
asked = [float(r["forecasts_per_decision"]) for r in rows("heldout/ablation.csv", variant="M")]
put("gate.low", pct(1 - max(asked), 0, False), 1 - max(asked), "results/heldout/ablation.csv: 1 − forecasts per decision of M, smallest")
put("gate.high", pct(1 - min(asked), 0, False), 1 - min(asked), "results/heldout/ablation.csv: 1 − forecasts per decision of M, largest")
lines = {}
for x in ("reserve-0", "reserve-8000", "reserve-64000", "reserve-128000", "unlocked", "recorded", "keep", "exact", "client-v01"):
    cell = []
    for pool in POOL:
        for k in ("0.5", "10"):
            r, at = one("heldout/sensitivity.csv", data=x, pool=pool, policy=M, K=k)
            cell.append(pct(r["J_vs_A"]))
    lines[x] = cell
tables["sensitivity"] = lines
scen = [r for r in rows("heldout/synthetic.csv", policy=M, K="0.5") if "all" not in r["data"]]
put("syn.scenarios", str(len(scen)), len(scen), "results/heldout/synthetic.csv")
worse = [r for r in scen if float(r["J_low"]) > 0]
put("syn.worse", str(len(worse)), len(worse), "results/heldout/synthetic.csv: M at K=0.5, scenarios with J_low > 0")
for s in ("21-retrieval", "17-adversarial", "15-expensive-wide", "08-resets"):
    r = next(x for x in scen if x["data"] == s)
    put(f"syn.{s}", pct(r["J_vs_A"]), float(r["J_vs_A"]), f"results/heldout/synthetic.csv: data={s}, policy={M}, K=0.5")
lines = []
for x in ("synthetic", "synthetic-transfer"):
    for k in KS:
        cell = []
        for p in (B, J, M):
            r, at = one("heldout/synthetic.csv", data=f"{x}: all S-mono scenarios", policy=p, K=k)
            if x == "synthetic":
                put(f"syn.{p[0]}.{k}", pct(r["J_vs_A"]), float(r["J_vs_A"]), at)
            cell.append(f"{pct(r['J_vs_A'])} {span(r['J_low'], r['J_high'])}")
        lines.append([f"`{x}`", k_usd(k), *cell])
table("synthetic", lines)
lines, below = [], 0
for r in rows("heldout/regret.csv"):
    below += int(float(r["below_optimum"]))
for data in ("trace", "synthetic"):
    for pool, (short, label) in POOL.items():
        for k in ("0.5", "2", "10"):
            d = {r["policy"]: r for r in rows("heldout/regret.csv", data=data, pool=pool, K=k)}
            if d:
                lines.append([f"`{'test' if data == 'trace' else data}`", label, k_usd(k), *(pct(d[p]["regret_of_totals"], 1, False) for p in (A, B, J, M, "J*-foresight"))])
                if data == "trace":
                    for p in (A, J, M, "J*-foresight"):
                        put(f"reg.{p[:2].rstrip('-').lower()}.{short}.{k}", pct(d[p]["regret_of_totals"], 1, False), float(d[p]["regret_of_totals"]), f"results/heldout/regret.csv: trace, {pool}, K={k}, {p}")
table("regret", lines)
put("below", str(below), below, "results/heldout/regret.csv: sum of below_optimum")
worst = {}
for r in rows("robustness/adversary.csv"):
    worst[r["pool"], r["policy"]] = max(worst.get((r["pool"], r["policy"]), 0), float(r["ratio"]))
pools = ("R-anthropic-tok30", "R-openai-maxin", "S-mono", "S-two")
table("adversary", [[p] + [f"{worst[x, p]:.2f}" for x in pools] for p in (A, B, H, I, J, M, O)])
put("adv.m", f"{max(worst[x, M] for x in pools):.2f}", max(worst[x, M] for x in pools), "results/robustness/adversary.csv: largest ratio of M")
put("adv.a", f"{max(worst[x, A] for x in pools):.2f}", max(worst[x, A] for x in pools), "results/robustness/adversary.csv: largest ratio of A")

# --- performance ---------------------------------------------------------------------------------------------------
if (ROOT / "results/performance/overhead.csv").exists():
    us = lambda x: f"{float(x) / 1e3:.2f}"
    lines = []
    for p in (A, H, I, J, O, K_, L, M):
        r, at = one("performance/overhead.csv", policy=p, candidates="4")
        w, _ = one("performance/overhead.csv", policy=p, candidates="32")
        lines.append([p, us(r["p50_ns"]), us(r["p95_ns"]), us(r["p99_ns"]), us(r["p999_ns"]), us(w["p50_ns"]), r["allocs"], r["bytes_per_session"]])
        if p in (J, M, O, A, I):
            put(f"lat.{p[0]}", us(r["p50_ns"]), float(r["p50_ns"]), at + ", p50 in µs")
            put(f"lat.{p[0]}.99", us(r["p99_ns"]), float(r["p99_ns"]), at + ", p99 in µs")
    put("lat.ratio", f"{out['lat.M']['value'] / out['lat.J']['value']:.0f}", out["lat.M"]["value"] / out["lat.J"]["value"], "median of M over median of J, 4 candidates")
    table("overhead", lines)
    lines = []
    for p in (J, O, M):
        for s in ("1000", "50000"):
            r = {x["workers"]: float(x["decisions_per_second"]) for x in rows("performance/throughput.csv", policy=p, sessions=s)}
            lines.append([p, big(s), *(f"{r[w] / 1e3:,.0f}K" for w in ("1", "2", "4", "8")), f"{r['8'] / r['1']:.1f}×"])
    table("throughput", lines)
    t = {r["mode"]: r for r in rows("performance/router_decide.csv")}
    for k in t:
        put(f"router.{k}", f"{float(t[k]['median_ns']) / 1e3:.1f}", float(t[k]["median_ns"]), f"results/performance/router_decide.csv: {k}, median in µs")
    table("router", [[f"`{k}`", f"{float(t[k]['median_ns']) / 1e3:.1f}", t[k]["bytes"], t[k]["allocs"]] for k in ("disabled", "shadow", "apply")])

# --- router and rerun ----------------------------------------------------------------------------------------------
suites = ROOT / "integration/results/suites.csv"
if suites.exists():
    with open(suites) as f:
        table("suites", [[r["tree"], *(big(r[k]) for k in ("tests", "passed", "failed", "skipped"))] for r in csv.DictReader(f)])
recheck = ROOT / "results/robustness/recheck.txt"
if recheck.exists():
    seen = [x for x in recheck.read_text().splitlines() if x.startswith(("same ", "DIFFERENT "))]
    same = sum(x.startswith("same ") for x in seen)
    put("recheck.same", str(same), same, "results/robustness/recheck.txt")
    put("recheck.files", str(len(seen)), len(seen), "results/robustness/recheck.txt")

(ROOT / "report/numbers.json").write_text(json.dumps({"numbers": out, "tables": tables}, indent=1, ensure_ascii=False) + "\n")
print(len(out), "numbers,", len(tables), "tables")
