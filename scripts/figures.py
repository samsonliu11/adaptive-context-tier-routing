"""Draw the report's figures from results/. Usage: figures.py [NAME...]"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parent.parent
INK, MUTED, GRID, GRAY = "#191919", "#666666", "#e6e6e6", "#a8a8a8"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
A, B, J, M, O = "A-stateless", "B-widest", "J-utility+risk", "M-hybrid", "O-netloss"
POOLS = {"R-anthropic-tok30": "Haiku 4.5 / Sonnet 5.6", "R-openai-maxin": "GPT-5.4 mini / GPT-5.4", "S-mono": "Synthetic prices, four tiers"}
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 9, "text.color": INK,
    "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID, "axes.titlesize": 9.5,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": .8, "axes.axisbelow": True, "lines.linewidth": 2, "xtick.major.size": 0, "ytick.major.size": 0,
    "xtick.minor.size": 0, "ytick.minor.size": 0, "savefig.dpi": 200, "savefig.bbox": "tight", "text.parse_math": False})


def rows(name, **where):
    with open(ROOT / "results" / name) as f:
        return [r for r in csv.DictReader(f) if all(r[k] == v for k, v in where.items())]


def key(color, label, line=True):
    return Line2D([], [], color=color, label=label, **({} if line else dict(marker="o", ls="", markersize=8)))


def save(fig, name, title, keys=()):
    h = fig.get_figheight()
    top = max(a.get_position().y1 for a in fig.axes) + .3 / h
    if keys:
        fig.legend(handles=list(keys), loc="lower left", bbox_to_anchor=(.02, top), ncol=len(keys), frameon=False, handlelength=1.4, borderaxespad=0)
        top += .3 / h
    fig.text(.02, top, title, fontsize=12, fontweight="bold", va="bottom")
    fig.savefig(ROOT / f"figures/{name}.png")
    plt.close(fig)


def usd(ax, axis="x"):
    getattr(ax, f"{axis}axis").set_major_formatter(lambda v, _: f"${v:g}")


def architecture():
    fig, ax = plt.subplots(figsize=(8.6, 3.5))
    ax.set(xlim=(0, 100), ylim=(3, 43)); ax.axis("off")

    def box(x, y, w, h, text, sub="", new=False):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1", fc="#eaf3fd" if new else "#ffffff", ec=BLUE if new else GRAY, lw=1.4))
        ax.text(x + w / 2, y + h / 2 + (1.6 if sub else 0), text, ha="center", va="center", fontsize=9, fontweight="bold")
        if sub:
            ax.text(x + w / 2, y + h / 2 - 2.2, sub, ha="center", va="center", fontsize=7.2, color=MUTED, linespacing=1.25)

    def arrow(a, b):
        ax.annotate("", b, a, arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.2, shrinkA=0, shrinkB=0))
    box(0, 30, 15, 11, "Client request", "Chat, Responses\nor Messages")
    box(20, 30, 17, 11, "Decision", "signals, rules,\nladder of models")
    box(42, 30, 20, 11, "Eligibility", "window, capability,\npolicy locks")
    box(67, 30, 15, 11, "Tool loop?", "stays on the model\nthat started it")
    box(87, 30, 13, 11, "Backend", "one model")
    for x, y in ((15, 20), (37, 42), (62, 67), (82, 87)):
        arrow((x, 35.5), (y, 35.5))
    box(42, 9, 20, 12, "Session policy", "scores each ladder step:\nvalue, tokens, cache")
    box(67, 9, 24, 12, "Overflow risk", "P(loop outgrows window)\n× loss of a refusal", new=True)
    box(14, 9, 20, 12, "Session memory", "held model, warm caches,\nloop lengths")
    arrow((34, 15), (42, 15)); arrow((67, 15), (62, 15)); arrow((52, 21), (52, 30))
    ax.text(53, 25.5, "new instruction only", fontsize=7.6, color=MUTED, va="center")
    ax.text(79, 5.5, "disabled · shadow · apply", ha="center", fontsize=8, color=BLUE)
    save(fig, "fig01_architecture", "Where the overflow risk enters the router")


def timeline():
    data = defaultdict(list)
    for r in rows("examples/timeline.csv"):
        data[r["label"]].append(r)
    fig, axes = plt.subplots(2, 1, figsize=(8.6, 4.6), sharex=True, sharey=True, gridspec_kw=dict(hspace=.35))
    for ax, (label, name, color) in zip(axes, (("A", "Stateless", BLUE), ("J at 2", "J, a refusal priced at $2", ORANGE))):
        d = data[label]
        i = [int(r["i"]) for r in d]
        ax.step(i, [int(r["window"]) / 1e3 for r in d], color=GRAY, lw=1.6, where="post")
        ax.plot(i, [int(r["demand"]) / 1e3 for r in d], color=color)
        hit = [(int(r["i"]), int(r["demand"]) / 1e3) for r in d if r["forced"] == "true"]
        if hit:
            ax.plot(*zip(*hit), "v", color="#ec4647", ms=9, mec="white", mew=1.2)
        ax.set_title(f"{name}: ${sum(float(r['cost']) for r in d):.2f}, {len(hit)} refused loops", fontweight="normal")
        ax.set(ylim=(0, 820), ylabel="thousand tokens")
    axes[1].set_xlabel("request in the session")
    save(fig, "fig02_demand_timeline", "Avoiding every refusal keeps a long history and costs more",
         [key(BLUE, "demand, stateless"), key(ORANGE, "demand, J"), key(GRAY, "window of the serving model"),
          Line2D([], [], color="#ec4647", marker="v", ls="", ms=8, label="refused, then compacted")])


def pareto():
    fig, axes = plt.subplots(1, 3, figsize=(8.6, 3.1), gridspec_kw=dict(wspace=.3))
    for ax, (pool, title) in zip(axes, POOLS.items()):
        d = defaultdict(dict)
        for r in rows("heldout/policies.csv", data="test", pool=pool):
            d[r["policy"]][float(r["K"])] = (float(r["refused_per_1000"]), float(r["cost_usd"]))
        base = d[A][0][1]
        for p, c in ((J, ORANGE), (M, BLUE)):
            pts = [d[p][k] for k in sorted(d[p])]
            ax.plot([x for x, _ in pts], [y / base for _, y in pts], "o-", color=c, ms=5, lw=1.4)
        for p, n, at in ((A, "A", (6, 4)), (B, "B", (6, 4)), ("H-quantile", "H", (6, 4)), ("J*-foresight", "J*", (-14, -11))):
            x, y = d[p][max(d[p])]
            ax.plot(x, y / base, "o", color=INK, ms=6, mec="white"); ax.annotate(n, (x, y / base), at, textcoords="offset points", fontsize=8.5)
        ax.set_title(title, fontsize=8.8); ax.set_xlabel("refused loops per 1,000 requests"); ax.set_xlim(left=0)
    axes[0].set_ylabel("token cost, stateless = 1")
    save(fig, "fig03_pareto", "Fewer refusals are bought with a higher bill", [key(BLUE, "M, K from $0 to $100"), key(ORANGE, "J, K from $0 to $100"), key(INK, "one setting each", False)])


def calibration():
    sets = json.loads((ROOT / "results/heldout/predictors.json").read_text())["sets"]
    names = {"test": "SWE-chat, test", "test-early": "SWE-chat, earlier", "test-later": "SWE-chat, later", "pi": "pi sessions", "agentlogs": "AgentLogs"}
    fig, axes = plt.subplots(1, 5, figsize=(8.6, 2.2), sharey=True, sharex=True, gridspec_kw=dict(wspace=.12))
    for ax, (s, title) in zip(axes, names.items()):
        ax.plot([0, .8], [0, .8], color=GRAY, lw=1)
        for m, c in (("curve", ORANGE), ("logistic", BLUE)):
            pts = [(b["predicted"], b["observed"]) for b in sets[s]["calibration"] if b["model"] == m]
            ax.plot(*zip(*pts), "o-", color=c, ms=4.5, lw=1.4)
        ax.set_title(title, fontsize=8.8); ax.set_xlabel("forecast"); ax.set_xticks([0, .4, .8]); ax.set_yticks([0, .4, .8])
    axes[0].set_ylabel("observed share")
    save(fig, "fig04_calibration", "Both forecasts understate the largest risks; the logistic one has the lower Brier score",
         [key(BLUE, "logistic, ten equal groups"), key(ORANGE, "growth curve"), key(GRAY, "perfect")])


def policies():
    order = [B, "D-minfit", "E-cost", "F-hysteresis", "G-rolling", "H-quantile", "I-utility", J, "K-confident", "L-selective", M]
    fig, axes = plt.subplots(1, 3, figsize=(8.6, 3.5), sharey=True, gridspec_kw=dict(wspace=.12))
    for ax, k in zip(axes, ("0.17", "2", "10")):
        d = {r["policy"]: r for r in rows("heldout/policies.csv", data="test", pool="R-anthropic-tok30") if float(r["K"]) == float(k)}
        for i, p in enumerate(order[::-1]):
            v, lo, hi = (100 * float(d[p][c]) for c in ("J_vs_A", "J_low", "J_high"))
            ax.plot([lo, hi], [i, i], color=BLUE, lw=2.2, alpha=.45, solid_capstyle="round"); ax.plot(v, i, "o", color=BLUE, ms=7, mec="white")
        ax.axvline(0, color=INK, lw=1); ax.set_title(f"a refusal costs ${k}"); ax.set_xlabel("cost with refusals, % vs stateless")
    axes[0].set_yticks(range(len(order)), order[::-1]); [t.set_color(INK) for t in axes[0].get_yticklabels()]
    save(fig, "fig05_policies", "At the measured $0.17 nothing beats stateless routing (test split, Haiku 4.5 / Sonnet 5.6)", [key(BLUE, "estimate and 95% interval")])


def transitions():
    fig, axes = plt.subplots(1, 3, figsize=(8.6, 2.7), sharey=True, gridspec_kw=dict(wspace=.1))
    for ax, (pool, title) in zip(axes, POOLS.items()):
        for p, c in ((J, ORANGE), (M, BLUE)):
            pts = sorted((float(r["K"]), float(r["switches_per_1000"])) for r in rows("heldout/policies.csv", data="test", pool=pool, policy=p) if float(r["K"]) > 0)
            ax.plot(*zip(*pts), "o-", color=c, ms=5)
        base = rows("heldout/policies.csv", data="test", pool=pool, policy=A)[0]
        ax.axhline(float(base["switches_per_1000"]), color=GRAY, lw=1.6)
        ax.set_xscale("log"); ax.set_xticks([.1, 1, 10, 100]); usd(ax); ax.set_title(title, fontsize=8.8); ax.set_xlabel("priced cost of a refusal, K")
    axes[0].set_ylabel("model changes per 1,000 requests"); axes[0].set_ylim(bottom=0)
    save(fig, "fig06_transitions", "Pricing refusals adds moves between tiers", [key(BLUE, "M"), key(ORANGE, "J"), key(GRAY, "stateless")])


def breakeven():
    fig, axes = plt.subplots(1, 3, figsize=(8.6, 2.9), gridspec_kw=dict(wspace=.25))
    for ax, (pool, title) in zip(axes, POOLS.items()):
        for p, c in ((B, AQUA), (J, ORANGE), (M, BLUE)):
            pts = sorted((float(r["K"]), 100 * float(r["J_vs_A"]), 100 * float(r["J_low"]), 100 * float(r["J_high"])) for r in rows("heldout/policies.csv", data="test", pool=pool, policy=p) if float(r["K"]) > 0)
            x, y, lo, hi = zip(*pts)
            ax.plot(x, y, color=c); ax.fill_between(x, lo, hi, color=c, alpha=.12, lw=0)
        ax.axhline(0, color=INK, lw=1); ax.axvline(.17, color=MUTED, lw=1, ls=(0, (3, 3)))
        ax.set_xscale("log"); ax.set_xticks([.01, .1, 1, 10, 100]); usd(ax); ax.set_title(title, fontsize=8.8); ax.set_xlabel("cost of a refusal, K")
    axes[0].set_ylabel("% vs stateless"); axes[0].text(.2, axes[0].get_ylim()[0] * .9, "measured\n$0.17", fontsize=7.8, color=MUTED)
    save(fig, "fig07_breakeven", "The break-even cost of a refusal depends on the prices", [key(BLUE, "M"), key(ORANGE, "J"), key(AQUA, "B, widest served tier"), key(GRAY, "band: 95% interval")])


def latency():
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.0), gridspec_kw=dict(wspace=.28, width_ratios=[1.35, 1]))
    d = {r["policy"]: r for r in rows("performance/overhead.csv", candidates="4")}
    order = [A, "I-utility", J, O, "K-confident", "L-selective", M]
    for i, p in enumerate(order[::-1]):
        v = [float(d[p][q]) / 1e3 for q in ("p50_ns", "p95_ns", "p99_ns", "p999_ns")]
        axes[0].plot([v[0], v[3]], [i, i], color=GRAY, lw=1.4)
        for x, c in zip(v, (BLUE, AQUA, ORANGE, INK)):
            axes[0].plot(x, i, "o", color=c, ms=7, mec="white")
    axes[0].set_xscale("log"); axes[0].set_yticks(range(len(order)), order[::-1]); axes[0].set_xlabel("microseconds per decision, 4 candidates"); axes[0].set_title("Offline policies")
    axes[0].xaxis.set_major_formatter(lambda v, _: f"{v:g}")
    r = {x["mode"]: float(x["median_ns"]) / 1e3 for x in rows("performance/router_decide.csv")}
    axes[1].barh([2, 1, 0], [r[m] for m in ("disabled", "shadow", "apply")], height=.5, color=BLUE)
    for y, m in zip((2, 1, 0), ("disabled", "shadow", "apply")):
        axes[1].text(r[m], y, f"  {r[m]:.1f}", va="center")
    axes[1].set_yticks([2, 1, 0], ["disabled", "shadow", "apply"]); axes[1].set_xlabel("microseconds per instruction"); axes[1].set_title("Router's session policy"); axes[1].set_xlim(0, max(r.values()) * 1.25)
    save(fig, "fig08_latency", "A decision takes microseconds", [key(BLUE, "P50", False), key(AQUA, "P95", False), key(ORANGE, "P99", False), key(INK, "P99.9", False)])


def memory():
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 2.7), gridspec_kw=dict(wspace=.28))
    d = [r for r in rows("performance/memory.csv", policy=J)]
    grow = sorted((int(r["sessions"]), float(r["heap_bytes"]) / 1e6) for r in d if (r["sessions"], r["requests_per_session"]) not in (("2000", "10"), ("2000", "1000")))
    flat = sorted((int(r["requests_per_session"]), float(r["bytes_per_session"])) for r in d if r["sessions"] == "2000")
    axes[0].plot(*zip(*grow), "o-", color=BLUE); axes[0].set(xlabel="sessions held", ylabel="heap, MB", title="Memory grows with sessions"); axes[0].xaxis.set_major_formatter(lambda v, _: f"{v / 1000:g}K")
    axes[1].plot(*zip(*flat), "o-", color=BLUE); axes[1].set(xlabel="requests in each session", ylabel="bytes per session", title="and not with their length", ylim=(0, 320)); axes[1].set_xscale("log"); axes[1].set_xticks([10, 100, 1000], ["10", "100", "1,000"])
    save(fig, "fig09_memory", "A session's policy state is 256 bytes")


def failures():
    d = [(r["data"].removeprefix("synthetic: "), 100 * float(r["J_vs_A"]), 100 * float(r["J_low"]), 100 * float(r["J_high"])) for r in rows("heldout/synthetic.csv", policy=M, K="0.5") if "all" not in r["data"] and "transfer" not in r["data"]]
    d.sort(key=lambda r: r[1])
    fig, ax = plt.subplots(figsize=(8.6, 5.0))
    for i, (_, v, lo, hi) in enumerate(d[::-1]):
        c = ORANGE if lo > 0 else BLUE
        ax.plot([0, v], [i, i], color=c, lw=6, solid_capstyle="butt"); ax.text(v + (1.2 if v >= 0 else -1.2), i, f"{v:+.1f}", va="center", ha="left" if v >= 0 else "right", fontsize=8)
    ax.axvline(0, color=INK, lw=1); ax.set_yticks(range(len(d)), [r[0] for r in d[::-1]]); ax.set_xlabel("M's cost with refusals at $0.50, % vs stateless"); ax.margins(x=.12)
    save(fig, "fig10_failures", "Where M fails on synthetic workloads", [key(BLUE, "not worse than stateless"), key(ORANGE, "worse, interval above zero")])


if __name__ == "__main__":
    (ROOT / "figures").mkdir(exist_ok=True)
    every = [architecture, timeline, pareto, calibration, policies, transitions, breakeven, latency, memory, failures]
    for f in every:
        if not sys.argv[1:] or f.__name__ in sys.argv[1:]:
            f(); print(f.__name__)
