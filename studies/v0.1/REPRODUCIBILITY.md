# Reproducibility

Needs Go 1.27 or later, Python 3.12 with the packages in `scripts/requirements.txt`, and `bash`. No network, no API key.

```bash
python3 -m venv .venv && .venv/bin/pip install -r scripts/requirements.txt
PYTHON=.venv/bin/python scripts/reproduce.sh
```

This builds the simulator, runs its tests, repeats every experiment, analysis and figure, and compares the results with the
ones shipped here. It takes about three minutes on an eight-core laptop and uses most of its cores.

| Step | Script | Output |
| --- | --- | --- |
| Held-out runs | `scripts/experiments.py [name...]` | `results/raw/*.csv.gz` |
| Calibration, adversary, timelines | `scripts/extra.sh` | `results/raw/`, `results/adversary.csv` |
| Tables, intervals, tests | `scripts/analyze.py` | `results/*.csv` |
| Exploratory follow-ups | `scripts/posthoc.sh` | `results/posthoc_*.csv` |
| Figures | `scripts/figures.py` | `figures/*.png` |
| Decision time and throughput | `scripts/timing.sh` | `results/overhead.csv`, `results/throughput.csv` |
| Compare two result folders | `scripts/compare.py EXPECTED ACTUAL` | |

**What repeats exactly.** Everything except timing, on the platform used here (Go 1.27.5, darwin/amd64). Other processors
may round floating-point sums differently in the last digits.

**Before the held-out runs.** `scripts/tune.py WORKDIR` repeats the tuning on development data that produced
`data/tuned.json`, and `bin/actr prior` the growth curves. `scripts/extract_trace.py` rebuilds `data/trace_features.csv.gz`
from the original dataset, which must be downloaded first:

| | |
| --- | --- |
| Dataset | <https://huggingface.co/datasets/semianalysisai/cc-traces-weka-with-subagents-060526> |
| Revision | `8a5df339ba3c31a48dd79a2f5ceb81e08679266b` |
| SHA-256 of the file | `954157040cbae47fef3bec70532bdb3406c75ed894e207e502461d70fa06639c` |

**Agreement with upstream.** To repeat the check against the router's own functions, copy the two `_dump_test.go` files of
`tests/upstream/` into `pkg/selection` and `pkg/sessionpolicy` of a clone at `56168028e` and run them. The simulator's tests
read the output that is stored here.

**Integrity.** `shasum -a 256 -c SHA256SUMS` checks every file. `evidence/freeze.sha256` holds the hashes from before the
held-out runs; [evidence/changes_after_freeze.md](evidence/changes_after_freeze.md) lists the files that changed since.
