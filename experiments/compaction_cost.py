"""What recorded compactions cost, apart from any assumed penalty.

Observed in the logs: prompt sizes, cache reads and writes, summary length,
seconds, files read again. Inferred: the summary request itself, which no log
records, and what the session would have paid had nothing been compacted. A
before-and-after comparison is not a causal effect of overflow.
Usage: compaction_cost.py [--splits a,b]. Writes results/compaction_*.
"""
import argparse, csv, gzip, json, math, random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent.parent
# USD per million tokens: input, cache read, 5-minute write, 1-hour write,
# output. https://platform.claude.com/docs/en/about-claude/pricing, read
# 2026-12-26; GPT-5.4 as in studies/v0.1/references/pricing.md.
OWN = {"claude-opus-4-7": (5, .5, 6.25, 10, 25), "claude-opus-4-6": (5, .5, 6.25, 10, 25), "claude-opus-4-5": (5, .5, 6.25, 10, 25), "claude-opus-4-1": (15, 1.5, 18.75, 30, 75),
       "claude-sonnet-4": (3, .3, 3.75, 6, 15), "claude-haiku-4-5": (1, .1, 1.25, 2, 5), "gpt-5.4-mini": (.75, .075, .75, .75, 4.5), "gpt-5.4": (2.5, .25, 2.5, 2.5, 15)}
AS_IF = {"claude-sonnet-5.6": (2, .1, 2.5, 4, 10), "gpt-5.4": (2.5, .25, 2.5, 2.5, 15), "claude-haiku-4.5": (1, .1, 1.25, 2, 5)}
CHARS = 3.5      # characters per token
SECOND = 0.002   # upstream's USD per second of waiting
AFTER = 20       # requests over which files read again are counted


def price(model):
    return next((p for name, p in OWN.items() if model.startswith(name)), None)


def load(splits):
    rows, events = defaultdict(list), []
    for name in ("swechat", "pi"):
        with gzip.open(ROOT / f"datasets/features/{name}.csv.gz", "rt") as f:
            for r in csv.DictReader(f):
                if r["split"] in splits:
                    rows[r["session"]].append({k: v if k in ("session", "group", "split", "model", "day") else float(v) for k, v in r.items()})
    with open(ROOT / "datasets/events.csv") as f:
        events = [e for e in csv.DictReader(f) if e["split"] in splits]
    return rows, events


def measure(rows, e, p):
    """Costs of one compaction at prices p, in USD; None without a neighbour."""
    i = int(e["next"])
    if i == 0:
        return None
    b, a = rows[i - 1], rows[i]
    inp, read, w5, w60, out = (x / 1e6 for x in p)
    held = min(b["tokens_in"], float(e["pre"]) or b["tokens_in"])
    dropped = b["tokens_in"] - a["tokens_in"]
    if dropped <= 0:
        return None
    ttl = 3600 if b["hour_cache"] else 1800 if "gpt" in b["model"] else 300
    warm = a["t"] - b["t"] - b["dur"] < ttl
    write = w60 if a["hour_cache"] else w5
    summary = float(e["summary_chars"]) / CHARS
    n = 0
    for r in rows[i:]:
        if n and r["compact"] in (1, 2):
            break
        n += 1
    fresh = a["tokens_in"] - a["cached"]
    d = dict(before=b["tokens_in"], after=a["tokens_in"], kept=a["cached"], summary_tokens=summary, requests_after=n, warm=int(warm),
             summary_call=(held * read if warm else held * write) + summary * out,
             rebuild=fresh * (write - read),
             reread=sum(r["rebuilt_chars"] for r in rows[i:i + AFTER]) / CHARS * write,
             saved_per_request=dropped * read)
    # Without a compaction the next request would also have written what is new.
    d["gross"] = d["summary_call"] + d["rebuild"] + d["reread"]
    d["repaid_after"] = d["gross"] / d["saved_per_request"]
    d["net"] = d["gross"] - d["saved_per_request"] * n
    d["wait"] = float(e["wait"]) if e["wait"] and e["why"] == "1" and (e["dataset"] == "swechat" or e["loop"] == "1") and 0 <= float(e["wait"]) <= 600 else math.nan
    return d


def quant(v, q):
    v = sorted(v)
    return v[min(int(q * len(v)), len(v) - 1)]


def summarize(items, keys, rng):
    """Means with 95% intervals from resampling repository groups, and medians."""
    out = {}
    for k in keys:
        by = defaultdict(list)
        for g, d in items:
            if not math.isnan(d[k]):
                by[g].append(d[k])
        v = [x for xs in by.values() for x in xs]
        if not v:
            continue
        gs, boots = list(by.values()), []
        for _ in range(1000):
            pick = [gs[rng.randrange(len(gs))] for _ in gs]
            boots.append(sum(map(sum, pick)) / sum(map(len, pick)))
        out[k] = dict(n=len(v), mean=round(sum(v) / len(v), 5), low=round(quant(boots, .025), 5), high=round(quant(boots, .975), 5), p10=round(quant(v, .1), 5), p50=round(quant(v, .5), 5), p90=round(quant(v, .9), 5))
    return out


KEYS = ["before", "after", "kept", "summary_tokens", "requests_after", "warm", "wait", "summary_call", "rebuild", "reread", "gross", "saved_per_request", "repaid_after", "net"]


def around(rows, events, size=20):
    """Failures, files read again and interruptions before and after."""
    out = defaultdict(list)
    for e in events:
        r, i = rows[e["session"]], int(e["next"])
        if i < size or len(r) < i + size:
            continue
        for k, f in dict(failed=lambda x: x["fails"] > 0, read_again=lambda x: x["again"], interrupted=lambda x: x["interrupted"], new_tokens=lambda x: x["chars"] / CHARS, output=lambda x: x["tokens_out"],
                         seconds=lambda x: x["dur"]).items():
            out[k].append((e["group"], sum(map(f, r[i - size:i])) / size, sum(map(f, r[i:i + size])) / size))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default="train,dev,ood")
    ap.add_argument("--name", default="development")
    a = ap.parse_args()
    rows, events = load(a.splits.split(","))
    rng = random.Random(7)
    done = [e for e in events if e["kind"] == "compact" and e["why"] in "12"]
    result = dict(splits=a.splits, events=len(done), own={}, as_if={}, around={}, overflow={})
    sets = {"Claude Code, automatic": lambda e, m: e["dataset"] == "swechat" and e["why"] == "1" and m.startswith("claude"),
            "Claude Code, automatic, inside a loop": lambda e, m: e["dataset"] == "swechat" and e["why"] == "1" and e["loop"] == "1" and m.startswith("claude"),
            "Claude Code, manual": lambda e, m: e["dataset"] == "swechat" and e["why"] == "2" and m.startswith("claude"),
            "Codex": lambda e, m: e["dataset"] == "swechat" and m.startswith("gpt"),
            "pi, Claude": lambda e, m: e["dataset"] == "pi" and "claude" in m,
            "pi, GPT": lambda e, m: e["dataset"] == "pi" and m.startswith("gpt")}
    table = []
    for name, test in sets.items():
        mine = [(e, rows[e["session"]]) for e in done if int(e["next"]) > 0 and test(e, rows[e["session"]][int(e["next"]) - 1]["model"])]
        own = [(e["group"], measure(r, e, price(r[int(e["next"]) - 1]["model"]))) for e, r in mine if price(r[int(e["next"]) - 1]["model"])]
        own = [x for x in own if x[1]]
        if own:
            result["own"][name] = summarize(own, KEYS, rng)
        for model, p in AS_IF.items():
            d = [(e["group"], measure(r, e, p)) for e, r in mine]
            d = [x for x in d if x[1]]
            if d:
                result["as_if"].setdefault(model, {})[name] = summarize(d, KEYS[7:], rng)
        cmp = around(rows, [e for e, _ in mine])
        if cmp:
            result["around"][name] = {}
            for k, v in cmp.items():
                by = defaultdict(list)
                for g, x, y in v:
                    by[g].append(y - x)
                gs, boots = list(by.values()), []
                for _ in range(1000):
                    pick = [gs[rng.randrange(len(gs))] for _ in gs]
                    boots.append(sum(map(sum, pick)) / sum(map(len, pick)))
                result["around"][name][k] = dict(n=len(v), before=round(sum(x for _, x, _ in v) / len(v), 4), after=round(sum(y for _, _, y in v) / len(v), 4), low=round(quant(boots, .025), 4), high=round(quant(boots, .975), 4))
    for ds in ("swechat", "pi"):
        o = [e for e in events if e["kind"] == "error" and e["why"] == "overflow" and e["dataset"] == ds]
        seen, rec = set(), defaultdict(int)
        for e in o:
            if (e["session"], e["next"]) in seen:
                rec["repeated"] += 1
                continue
            seen.add((e["session"], e["next"]))
            r, i = rows[e["session"]], int(e["next"])
            rec["refusals"] += 1
            if i >= len(r):
                rec["session_ended"] += 1
            elif r[i]["compact"]:
                rec["compacted_and_went_on"] += 1
            elif i and r[i]["tokens_in"] < .7 * r[i - 1]["tokens_in"]:
                rec["went_on_smaller"] += 1
            else:
                rec["went_on"] += 1
        result["overflow"][ds] = dict(rec)
    (ROOT / f"results/compaction_{a.name}.json").write_text(json.dumps(result, indent=1) + "\n")
    for name, s in result["own"].items():
        print("==", name)
        for k, v in s.items():
            print(f"  {k:18} n={v['n']:4} mean {v['mean']:>10.3f} [{v['low']:.3f}, {v['high']:.3f}]  p10/50/90 {v['p10']:.3f} {v['p50']:.3f} {v['p90']:.3f}")
    print(json.dumps(result["around"], indent=0)[:2600])
    print(result["overflow"])
    if a.name == "train":  # the simulated client behaves like the median recorded one
        own = result["own"]["Claude Code, automatic"]
        reread = own["reread"]["mean"]
        mine = [measure(rows[e["session"]], e, (1e6, 1e-6, 1e6, 1e6, 0)) for e in done if e["why"] == "1" and int(e["next"]) > 0]
        mine = [d for d in mine if d]
        static = quant([d["kept"] for d in mine], .5)
        client = dict(static=int(static), summary=int(quant([d["after"] for d in mine], .5) - static + sum(d["reread"] for d in mine) / len(mine)), summary_out=int(own["summary_tokens"]["p50"]))
        (ROOT / "data/client.json").write_text(json.dumps(client) + "\n")
        print(client, "wait", own["wait"])
