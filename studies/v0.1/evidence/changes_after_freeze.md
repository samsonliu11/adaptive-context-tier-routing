# Changes after the freeze

`freeze.sha256` was written at 2026-12-25T18:05:15Z, before any policy ran on the evaluation split. Everything below came
later. No policy, engine rule, tuned parameter, prior or preregistered test changed.

| File | Change | Effect on frozen results |
| --- | --- | --- |
| `sim/main.go` | new `throughput` command; memory measurement no longer underflows for policies without state | none |
| `sim/model.go` | two corrected price pools, `R-openai-maxin` and `R-anthropic-tok30` | none: they run only when named, and deleting them restores the frozen hash |
| `scripts/analyze.py` | runs in parallel; adds the calibration table. The frozen version is kept as `evidence/analyze_frozen.py` | every earlier table is byte-identical |
| `scripts/extra.sh`, `scripts/timing.sh` | new; calibration, adversary, timelines and timing as scripts | none |
| `scripts/posthoc.sh`, `scripts/posthoc.py`, `data/posthoc_state.json` | new; exploratory analyses | none |
| `scripts/figures.py` | new | none |

The exploratory analyses were chosen after seeing the held-out results:

1. `posthoc_state`: `W` with and without the session's own loops.
2. `posthoc_pools`: the comparisons on the corrected real pools.
3. `posthoc_equal_protection`: cost at the forced-compaction rate of widest-served.
4. `posthoc_objective`: every policy's objective against `W` and against stateless.
