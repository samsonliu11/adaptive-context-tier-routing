"""Run every experiment on the evaluation split. Usage: experiments.py [name...]"""
import gzip, json, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

root = Path(__file__).resolve().parent.parent
raw = root / "results/raw"
raw.mkdir(parents=True, exist_ok=True)
SY = ["-set", "synth", "-split", "eval", "-seeds", "30", "-prior", "data/prior_synth.json", "-tuned", "data/tuned.json"]
TR = ["-set", "trace", "-split", "eval", "-budget", "10", "-prior", "data/prior_trace.json", "-tuned", "data/tuned.json"]
P3 = ["-pools", "S-mono,R-anthropic,R-openai"]
C = ["-by", "cluster"]

best = json.loads((root / "data/tuned.json").read_text())["I-release"]
ablate = [dict(Policy="I-release", Label=label, **{**best, **change}) for label, change in [
    ("full", {}), ("no risk term", dict(Loss=0)), ("no account", dict(NoAcct=True)),
    ("no forecast", dict(NoForecast=True)), ("no cold-cache netting", dict(NoNet=True)),
    ("no return cost", dict(Ret=-1)), ("no friction", dict(Friction=0)),
    ("lambda 0.25", dict(Lambda=.25)), ("lambda 1", dict(Lambda=1)), ("prior weight 4", dict(Weight=4)),
    ("loss 0.1", dict(Loss=.1))]]
(root / "data/ablations.json").write_text(json.dumps(ablate, indent=0))

runs = {
    "main_synth": [*SY], "main_trace": [*TR, "-pools", "S-mono,S-steep,S-widecheap,R-anthropic,R-openai,R-mixed"],
    "frontier_synth": [*SY, *C, "-variants", "data/frontier.json"],
    "frontier_trace": [*TR, *C, *P3, "-variants", "data/frontier.json"],
    "unlocked_synth": [*SY, *C, "-lock=false"], "unlocked_trace": [*TR, *C, *P3, "-lock=false"],
    "ablation_synth": [*SY, *C, "-variants", "data/ablations.json"],
    "ablation_trace": [*TR, *C, *P3, "-variants", "data/ablations.json"],
    "exact_synth": [*SY, *C, "-exact"], "exact_trace": [*TR, *C, *P3, "-exact"],
    "realpools_synth": [*SY, *C, "-pools", "R-anthropic,R-openai,R-mixed"],
    "gap5_trace": [*TR, *C, *P3, "-gap", "5"], "gap30_trace": [*TR, *C, *P3, "-gap", "30"],
    "reserve8k_trace": [*TR, *C, *P3, "-reserve", "8000"], "reserve64k_trace": [*TR, *C, *P3, "-reserve", "64000"],
    "swapprior_synth": [*SY, *C, "-prior", "data/prior_trace.json"],
    "swapprior_trace": [*TR, *C, *P3, "-prior", "data/prior_synth.json"],
    "noprior_synth": [*SY, *C, "-prior", ""], "noprior_trace": [*TR, *C, *P3, "-prior", ""],
    "oracle_synth": [*SY, "-seeds", "10", "-sessions", "6", "-keep", "-oracle", "1000000"],
    "oracle_trace": [*TR, *P3, "-keep", "-oracle", "1000000"],
}

def run(name):
    t, out = time.time(), raw / f"{name}.csv"
    subprocess.run(["bin/actr", "run", *runs[name], "-out", str(out)], cwd=root, check=True)
    with open(out, "rb") as f, gzip.GzipFile(f"{out}.gz", "wb", mtime=0) as g:
        shutil.copyfileobj(f, g)
    out.unlink()
    return f"{name:18} {time.time() - t:5.1f} s"

names = sys.argv[1:] or list(runs)
with ThreadPoolExecutor(2) as pool:  # each run already uses most cores
    for line in pool.map(run, names):
        print(line, flush=True)
