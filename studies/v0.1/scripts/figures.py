"""Draw the report's figures from results/. Static PNG, light surface."""
import csv
import math
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter, MaxNLocator, NullLocator

root = Path(__file__).resolve().parent.parent
INK, MUTED, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
GRAY = "#a8a8a8"
W, I, A = "W-utility+risk", "I-release", "A-widest"
COLOR = {W: "#257de0", I: "#f47230", A: "#00b894"}
NAME = {W: "W: utility + overflow risk", I: "I: regret-bounded release", A: "A: widest served (PR #9261)"}
CELLS = [("synth", "synthetic S-mono", "Synthetic scenarios, S-mono prices"), ("trace", "S-mono", "Agent traces, S-mono prices"),
         ("trace", "R-anthropic", "Agent traces, Haiku 4.5 / Sonnet 5.6"), ("trace", "R-openai", "Agent traces, GPT-5.4 mini / GPT-5.4")]
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 9,
    "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID,
    "axes.titlesize": 9.5, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": .8, "axes.axisbelow": True,
    "lines.linewidth": 2, "lines.solid_capstyle": "round", "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
    "xtick.major.size": 0, "ytick.major.size": 0, "savefig.dpi": 200, "savefig.bbox": "tight"})


def table(name):
    with open(root / f"results/{name}.csv") as f:
        return list(csv.DictReader(f))


def head(fig, text, sub, keys=(), gap=.32):
    """Title, subtitle and legend, stacked in inches above the panels."""
    h = fig.get_figheight()
    top = max(ax.get_position().y1 for ax in fig.axes) + gap / h
    if keys:
        fig.legend(handles=keys, loc="lower left", bbox_to_anchor=(0, top), ncol=len(keys), frameon=False, fontsize=9, labelcolor=INK,
                   handletextpad=.5, borderaxespad=0, columnspacing=1.8)
        top += .30 / h
    fig.text(.008, top, sub.replace("$", r"\$"), fontsize=9, color=MUTED, va="bottom")
    fig.text(.008, top + .22 / h, text.replace("$", r"\$"), fontsize=12.5, fontweight="bold", color=INK, va="bottom")


def dot(c, label):
    return Line2D([], [], color=c, marker="o", ls="", markersize=8, markeredgecolor=SURFACE, markeredgewidth=1.2, label=label)


def save(fig, name):
    fig.savefig(root / f"figures/{name}.png")
    plt.close(fig)


def frontier():
    rows = defaultdict(dict)
    for r in table("frontier"):
        rows[r["cell"]][r["policy"]] = (float(r["forced_per_1k"]), float(r["cost_usd"]))
    fig, axes = plt.subplots(2, 2, figsize=(9.4, 6.6), gridspec_kw=dict(hspace=.42, wspace=.2))
    for ax, (s, c, name) in zip(axes.flat, CELLS):
        cell = rows[f"{s} {c}"]
        base = cell["0-stateless"][1]
        pct = {p: (x, 100 * (y / base - 1)) for p, (x, y) in cell.items()}
        ax.set_title(name)
        for p, (x, y) in pct.items():
            if not p.startswith((W, I, A)):
                ax.plot(x, y, "o", color=GRAY, ms=5, mec=SURFACE, mew=.8, zorder=2)
        for fam in (W, I):
            pts = [v for p, v in pct.items() if p.startswith(fam)]
            ax.plot(*zip(*pts), color=COLOR[fam], marker="o", ms=6, mec=SURFACE, mew=1.2, zorder=4 if fam == W else 3)
        ax.plot(*pct[A], "o", color=COLOR[A], ms=10, mec=SURFACE, mew=1.5, zorder=5)
        end = (0, 13, "center") if c == "R-openai" else (9, 0, "left")
        for p, text, dx, dy, ha in ((A, "A", 9, 5, "left"), ("0-stateless", "stateless", 6, -13, "right"), (f"{W} [loss=5]", r"loss \$5", *end)):
            ax.annotate(text, pct[p], (dx, dy), textcoords="offset points", fontsize=8.5, color=INK, ha=ha, va="center")
        ax.set_xlabel("Forced compactions per 1,000 requests")
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:+.0f}%" if v else "0%"))
        ax.set_xlim(left=-.03 * max(x for x, _ in pct.values()))
        lo, hi = ax.get_ylim()
        ax.set_ylim(lo - .08 * (hi - lo), hi)
    axes[0, 0].set_ylabel("Cost against stateless")
    axes[1, 0].set_ylabel("Cost against stateless")
    head(fig, "Pricing overflow risk beats the widest tier on S-mono prices and ties it on Haiku / Sonnet",
         "Held-out sessions. Down and left is better. Lines sweep the loss an operator puts on a forced compaction from $0 to $5.",
         [dot(COLOR[W], NAME[W]), dot(COLOR[I], NAME[I]), dot(COLOR[A], NAME[A]), dot(GRAY, "Other policies and settings")])
    save(fig, "fig1_cost_risk_frontier")


def k_sweep():
    d = defaultdict(lambda: defaultdict(list))
    for r in table("k_sweep"):
        d[r["set"], r["cell"]][r["policy"]].append([float(r[k]) for k in ("K_usd", "J_vs_stateless", "ci_lo", "ci_hi")])
    fig, axes = plt.subplots(2, 2, figsize=(9.4, 6.4), gridspec_kw=dict(hspace=.42, wspace=.18))
    for ax, (s, c, name) in zip(axes.flat, CELLS):
        ax.set_title(name)
        for p in (A, W, I):
            k, y, lo, hi = zip(*d[s, c][p])
            x = range(len(k))
            ax.fill_between(x, lo, hi, color=COLOR[p], alpha=.10, lw=0)
            ax.plot(x, y, color=COLOR[p], marker="o", ms=6, mec=SURFACE, mew=1.2)
        ax.axhline(1, color=MUTED, lw=1.5, ls=(0, (6, 4)), zorder=1)
        lo, hi = ax.get_ylim()
        ax.set_ylim(min(lo, 1 - .12 * (hi - lo)), hi)
        ax.annotate("stateless = 1", (0, 1), (0, -5), textcoords="offset points", fontsize=8, color=MUTED, va="top", ha="left")
        ax.set_xticks(range(len(k)), [f"{v:g}" for v in k])
        ax.set_xlabel("Assumed loss of a forced compaction, K (USD)")
    for ax in axes[:, 0]:
        ax.set_ylabel("Cost + K × forced compactions,\nagainst stateless")
    head(fig, "On real traces, holding a tier pays only when a compaction costs dollars, not cents",
         "Held-out sessions, 95% bootstrap bands. Below 1 is better than stateless. W and I are told K.", [dot(COLOR[p], NAME[p]) for p in (W, I, A)])
    save(fig, "fig2_loss_sweep")


def timeline():
    fig, axes = plt.subplots(4, 2, figsize=(9.4, 7), sharex="col", sharey="col", gridspec_kw=dict(hspace=.38, wspace=.14))
    show = [("0-stateless", "Stateless"), (A, "A: widest served"), (W, "W: utility + risk"), (I, "I: release")]
    for col, (name, name_of) in enumerate((("decreasing", "From 180K to 90K, 20K and 2K tokens"), ("compaction", "A client that compacts by itself"))):
        rows = defaultdict(list)
        with open(root / f"results/raw/timeline_{name}.csv") as f:
            for r in csv.DictReader(f):
                rows[r["policy"]].append(r)
        for ax, (p, label) in zip(axes[:, col], show):
            r = rows[p]
            x = [int(v["i"]) for v in r]
            ax.fill_between(x, [int(v["demand"]) / 1024 for v in r], step="mid", color=GRAY, alpha=.45, lw=0)
            ax.step(x, [int(v["window"]) / 1024 for v in r], where="mid", color="#257de0")
            f = [i for i, v in zip(x, r) if v["forced"] == "true"]
            ax.plot(f, [int(r[i]["window"]) / 1024 for i in f], "v", color="#dc3c3d", ms=8, mec=SURFACE, mew=1, clip_on=False, zorder=5)
            cost = sum(float(v["cost"]) for v in r)
            moves = sum(a["model"] != b["model"] for a, b in zip(r, r[1:]))
            ax.set_title(rf"{label}: \${cost:.2f}, {moves} switch{'' if moves == 1 else 'es'}, {len(f)} forced", fontweight="normal")
            ax.set_yscale("log", base=2)
            ax.set_yticks([32, 128, 256, 1024], ["32K", "128K", "256K", "1M"])
            ax.set_ylim(8, 1400)
            ax.margins(x=.01)
        axes[-1, col].set_xlabel("Request of the session")
        axes[0, col].text(0, 1.27, name_of, transform=axes[0, col].transAxes, fontsize=10, fontweight="bold")
    head(fig, "Which window serves each request", "One held-out synthetic session per column, S-mono prices.", gap=.62, keys=[Line2D([], [], color="#257de0", label="Window of the serving model"), matplotlib.patches.Patch(color=GRAY, alpha=.45, label="Prompt + output reserve"),
              Line2D([], [], color="#dc3c3d", marker="v", ls="", ms=8, label="Forced compaction")])
    save(fig, "fig3_timelines")


def scenarios():
    d = defaultdict(dict)
    for r in table("scenarios"):
        d[r["cell"]][r["policy"]] = float(r["J_usd"])
    names = sorted(d)
    fig, ax = plt.subplots(figsize=(8.6, 6.4))
    for i, n in enumerate(names):
        v = {p: d[n][p] / d[n]["0-stateless"] for p in (A, W, I)}
        ax.plot([min(v.values()), max(v.values())], [i, i], color=GRID, lw=2, zorder=1)
        for p, dy in ((A, 0), (W, -.17), (I, .17)):
            ax.plot(v[p], i + dy, "o", color=COLOR[p], ms=8, mec=SURFACE, mew=1.5, zorder=3)
    ax.axvline(1, color=MUTED, lw=1.5, ls=(0, (6, 4)), zorder=2)
    ax.annotate("stateless = 1", (1, 1), (-6, -8), xycoords=("data", "axes fraction"), textcoords="offset points", fontsize=8, color=MUTED, ha="right")
    ax.set_yticks(range(len(names)), [f"{n[:2]}  {n[3:].replace('-', ' ')}" for n in names], color=INK)
    ax.set_ylim(len(names) - .4, -.7)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Cost + $0.50 × forced compactions, against stateless")
    head(fig, "Stateless still beats W in 7 of 20 synthetic scenarios", "Held-out sessions, 600 per scenario. Left is better. A missing dot lies under another one.", [dot(COLOR[p], NAME[p]) for p in (W, I, A)])
    save(fig, "fig4_scenarios")


def ablation():
    d = defaultdict(dict)
    for r in table("ablation"):
        d[r["cell"]][r["policy"].split("[")[1][:-1]] = (float(r["cost_usd"]), float(r["forced_per_1k"]))
    cells = [("synth synthetic S-mono", "Synthetic scenarios, S-mono prices"), ("trace S-mono", "Agent traces, S-mono prices")]
    fig, axes = plt.subplots(2, 2, figsize=(9.4, 6), sharey=True, gridspec_kw=dict(hspace=.5, wspace=.08))
    for row, (c, cell) in enumerate(cells):
        names = [n for n in d[c] if n != "full"]
        for col, (k, unit) in enumerate((("Cost", "%"), ("Forced compactions per 1,000", ""))):
            ax = axes[row, col]
            v = [100 * (d[c][n][0] / d[c]["full"][0] - 1) if col == 0 else d[c][n][1] - d[c]["full"][1] for n in names]
            ax.barh(range(len(names)), v, height=.55, color=COLOR[I])
            ax.axvline(0, color=MUTED, lw=1)
            for i, x in enumerate(v):
                ax.annotate(f"{x:+.1f}{unit}", (x, i), (4 if x >= 0 else -4, 0), textcoords="offset points", va="center", ha="left" if x >= 0 else "right", fontsize=8, color=INK)
            ax.set_yticks(range(len(names)), names, color=INK)
            ax.set_ylim(len(names) - .4, -.6)
            ax.margins(x=.2)
            ax.xaxis.set_major_locator(MaxNLocator(6, integer=True))
            ax.grid(axis="y", visible=False)
            ax.set_title(f"{cell}: {k.lower()}" if col == 0 else k, fontsize=9)
            ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _, u=unit: f"{x:+.0f}{u}" if x else "0"))
    head(fig, "The risk term does almost all of the work", "Change when one part of I is removed or reset, against the full policy (loss $0.50).")
    save(fig, "fig5_ablation")


def calibration():
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.9), sharey=True, gridspec_kw=dict(wspace=.1))
    for ax, (s, name) in zip(axes, (("synth", "Synthetic coding agent"), ("trace", "Agent traces"))):
        r = [v for v in table("calibration") if v["set"] == s and v["bin"] != "all" and float(v["predicted"]) > .002]
        x, y = [float(v["predicted"]) for v in r], [float(v["observed"]) for v in r]
        lo = [max(float(v["ci_lo"]), 2e-4) for v in r]
        ax.vlines(x, lo, [float(v["ci_hi"]) for v in r], color=COLOR[W], lw=1.5, alpha=.5)
        ax.plot(x, y, "o", color=COLOR[W], ms=8, mec=SURFACE, mew=1.5)
        ax.plot([2e-3, 1], [2e-3, 1], color=MUTED, lw=1.5, ls=(0, (6, 4)), zorder=1)
        ax.set(xscale="log", yscale="log", xlim=(2e-3, 1), ylim=(2e-4, 1))
        ax.set_title(name)
        for a in (ax.xaxis, ax.yaxis):
            a.set_major_formatter(FuncFormatter(lambda v, _: f"{100 * v:g}%"))
            a.set_minor_locator(NullLocator())
        ax.set_xlabel("Forecast chance that the loop outgrows the window")
    axes[0].set_ylabel("Share that did")
    axes[1].text(.013, .02, "forecast = outcome", fontsize=8, color=MUTED, rotation=33, ha="center")
    head(fig, "The overflow forecast is close, and pessimistic on real traces", "Held-out loops against four windows, binned by forecast; 95% bootstrap intervals.")
    save(fig, "fig6_calibration")


def adversary():
    d = defaultdict(lambda: defaultdict(float))
    for r in table("adversary"):
        d[r["policy"]][r["pool"]] = max(d[r["policy"]][r["pool"]], float(r["ratio"]))
    names = {"0-stateless": "Stateless", A: "A: widest served", "D-mincost": "D: myopic cost", "U-payback": "U: payback", "V-utility": "V: utility",
             W: "W: utility + risk", "E-hysteresis": "E: hysteresis", "H-voc": "H: value of computation", I: "I: release"}
    pools = ["S-mono", "S-steep", "R-anthropic", "R-openai"]
    fig, axes = plt.subplots(1, 4, figsize=(9.4, 3.4), sharey=True, gridspec_kw=dict(wspace=.12))
    for ax, pool in zip(axes, pools):
        v = [d[p][pool] for p in names]
        ax.barh(range(len(names)), [x - 1 for x in v], left=1, height=.55, color=[COLOR.get(p, GRAY) for p in names])
        for i, x in enumerate(v):
            ax.annotate(f"{x:.2f}", (x, i), (4, 0), textcoords="offset points", va="center", fontsize=8, color=INK)
        ax.set_title(pool)
        ax.set_yticks(range(len(names)), names.values(), color=INK)
        ax.set_ylim(len(names) - .4, -.6)
        ax.set_xlim(1, max(v) * 1.22 - .1)
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("Cost over optimum")
    head(fig, "Worst case found: 1.5 times the optimum for I, 2.1 for W, 5.1 for A", "Largest ratio over an adaptive adversary and 600 random demand sequences, without a tool-loop lock.")
    save(fig, "fig7_adversary")


def overhead():
    rows, thr = table("overhead"), table("throughput")
    fig, axes = plt.subplots(1, 3, figsize=(9.4, 3.3), gridspec_kw=dict(wspace=.32))
    for ax, q, name in ((axes[0], "p50_ns", "Median decision time"), (axes[1], "p99_ns", "99th percentile")):
        for p in (A, W, I):
            r = [v for v in rows if v["policy"] == p]
            ax.plot([int(v["candidates"]) for v in r], [float(v[q]) / 1000 for v in r], color=COLOR[p], marker="o", ms=6, mec=SURFACE, mew=1.2)
        ax.set_xscale("log", base=2)
        ax.set_xticks([2, 4, 8, 16, 32], ["2", "4", "8", "16", "32"])
        ax.set_ylim(bottom=0)
        ax.set_title(name)
        ax.set_xlabel("Candidate models")
        ax.set_ylabel("µs")
    for p in (A, W, I):
        r = [v for v in thr if v["policy"] == p and v["sessions"] == "50000"]
        axes[2].plot([int(v["workers"]) for v in r], [float(v["decisions_per_second"]) / 1e6 for v in r], color=COLOR[p], marker="o", ms=6, mec=SURFACE, mew=1.2)
    axes[2].set_ylim(bottom=0)
    axes[2].set_xticks([1, 2, 4, 8])
    axes[2].set_title("Throughput, 50,000 sessions")
    axes[2].set_xlabel("Workers")
    axes[2].set_ylabel("Million decisions per second")
    head(fig, "A decision takes microseconds", "Policy code only, without the router around it. Best of three runs on an Intel i9-9880H laptop that was busy with other work.", [dot(COLOR[p], NAME[p]) for p in (W, I, A)])
    save(fig, "fig8_overhead")


if __name__ == "__main__":
    (root / "figures").mkdir(exist_ok=True)
    for f in (frontier, k_sweep, timeline, scenarios, ablation, calibration, adversary, overhead):
        f()
