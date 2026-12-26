# Reproducibility

Measured with Go 1.27.5 and Python 3.12 on macOS 14.2.1, Intel i9-9880H (8 cores), 16 GB. The numeric features are in the
repository, so nothing has to be downloaded except the Python packages.

```
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
go build -o bin/actr ./experiments/actr
```

## Check without rerunning the study: about two minutes

```
scripts/verify.sh
```

It runs the tests, checks the frozen hashes at their commits, rebuilds every number, table and Markdown report from the
results, and compares them with the files here. It also recomputes the results and the
printed tables from the raw rows with separate code, `scripts/audit.py` and `scripts/audit_tables.py`.

## Rerun the study

| Step | Command | Time, 4 workers | Result |
| --- | --- | --- | --- |
| Compaction costs | `python experiments/compaction_cost.py` | 20 s | `results/compaction_development.json` |
| Held-out evaluation | `scripts/evaluate.sh test "test-early,test-later" 3000 42 build/heldout` | 8 min | rows in `build/heldout` |
| Its analysis | `python experiments/analyze.py build/heldout build/analysis` | 5 min | compare with `results/heldout` |
| Follow-up | `scripts/followup.sh build/followup` | 40 s | rows in `build/followup` |
| Its analysis | `python experiments/followup.py build/followup build/followup-analysis` | 1 min | compare with `results/followup` |
| Post-hoc variants | `scripts/posthoc.sh build/posthoc build/posthoc.csv` | 15 s | compare with `results/heldout/posthoc.csv` |
| Adversary | `scripts/performance.sh adversary` | 10 s | `results/robustness/adversary.csv` |
| Time and throughput | `scripts/performance.sh timing` | 4 min, quiet machine | `results/performance` |
| Figures and reports | `python scripts/figures.py && python scripts/report.py` | 2 min | needs XeLaTeX, Times New Roman, Menlo, Songti SC and TC |

`scripts/compare_rows.py OLD NEW` compares two sets of rows. Counts must be equal. Amounts are printed with nine digits; rows
made before v0.8.0 may differ in the ninth, because parallel workers added them in varying order. That is fixed now.

Times and throughput depend on the machine and on what else runs. Everything else is deterministic.

## Seeds

| Use | Seeds |
| --- | --- |
| Synthetic sessions for the forecast; held-out; follow-up | 1000 to 1019; 3000 to 3041; 4000 to 4041 |
| Bootstrap and sign-flip tests | fixed in `experiments/analyze.py` and `experiments/followup.py` |

## Rebuild the datasets

[datasets/README.md](datasets/README.md#rebuild) has the commands. They read about 3.4 GB of SWE-chat and pi logs and parts
of AgentLogs, and keep reduced files in `datasets/raw/`, which git ignores, at the revisions in `datasets/revisions.json`. Those logs hold other people's
conversations. Do not commit or share them. The rebuilt features must match the hashes in `datasets/manifest.json`.

## Fit and tune again

`python experiments/predictors.py` fits the forecasts, `python experiments/tune.py` tunes the policies. Both read train and
dev only. Their output is in `data/`, and its hashes are part of both freezes.

## The router

[integration/README.md](integration/README.md) has the patches and the commands. One test binary is about 280 MB, and one full
suite takes 5 to 25 minutes.

## Integrity

`shasum -a 256 -c SHA256SUMS` checks every file. The hashes were made on the author's machine and no third party has
timestamped them.
