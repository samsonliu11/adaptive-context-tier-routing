# Changelog

Versions are local milestones. Nothing here has been published.

## 0.3.0 - 2026-12-26

- Policies A to M, two perfect-foresight bounds and the offline optimum N in one engine; `experiments/tune.py` tunes them by one criterion.
- M-hybrid prices the whole coming loop, a compaction inside it included.
- Four new synthetic workloads: retrieval, reasoning, bursts, marathon.
- Comparison on the validation split in `results/validation/`.
- Fixed: the offline optimum could not open on a model that a wrong prompt estimate admits, so on `13-bad-estimates` some policies beat it. v0.1's optimum has the same flaw; its sources and results stay as they were.

## 0.2.0 - 2026-12-26

- Three datasets of recorded agent sessions as numeric features, with frozen splits by repository and date.
- Cost of 902 recorded compactions, `experiments/compaction_cost.py`.
- Twelve forecasts of a loop outgrowing its window, `experiments/predictors.py`; a logistic forecast on eight inputs is used from here on.
- The v0.1 simulator split into packages; twelve policies reproduce v0.1's decisions exactly.

## 0.1.0 - 2026-12-25

- Original simulation study, unchanged in `studies/v0.1/`.
