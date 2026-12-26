# Results

| Files | Made by |
| --- | --- |
| `compaction_*.json` | `experiments/compaction_cost.py` |
| `tuning.csv` | `experiments/tune.py` |
| `validation/` | `scripts/evaluate.sh` and `experiments/analyze.py` on the validation split, before the freeze |
| `heldout/` | the same on the held-out splits, once; `predictors.json` by `experiments/predictors.py --final`; `posthoc.csv` by `scripts/posthoc.sh` |
| `heldout/{adversary,overhead,throughput}.csv` | first measurements, before O-netloss existed; superseded by `robustness/` and `performance/` |
| `followup/` | `scripts/followup.sh` and `experiments/followup.py`; `development_rows.csv` holds the comparison that chose O-netloss, before its freeze |
| `performance/`, `robustness/adversary.csv` | `scripts/performance.sh`; `router_decide.csv` by `scripts/router_bench.py` from the router's benchmark |
| `robustness/recheck.txt` | `scripts/compare_rows.py`, recorded rows against a full rerun |
| `examples/timeline.csv` | the session of Figure 2, `data/timeline.json` |

The rows per repository group behind every interval are in `evidence/heldout-rows/` and `evidence/followup-rows/`.
Costs are simulated USD at list prices.
