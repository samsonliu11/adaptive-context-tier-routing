# What changed after each freeze

The sources, forecasts and tuned parameters were hashed before the held-out splits were evaluated.

| Freeze | Hashes | Plan | Commit |
| --- | --- | --- | --- |
| Main evaluation | `freeze-0.4.sha256` | `experiments/PLAN.md` | `d93b9bb` |
| Follow-up | `freeze-followup.sha256` | `experiments/PLAN-followup.md` | `6b0651f` |

After the first freeze two files changed: `algorithms/registry.go` and `algorithms/utility.go`.
Both add the follow-up policy O-netloss and its `Net` parameter. The code paths of policies A to N are the same, because `Net` is false for them.
The idea for O-netloss came from looking at the results on `test`, so its results on `test` are labelled post hoc.
Its confirmation used the `unused` split, which nothing had read before.

No frozen file changed between the second freeze and tag `v0.4.0`. Check at that tag with:

    shasum -a 256 -c evidence/freeze-followup.sha256

Two things changed for v0.8.0:

- `algorithms/utility.go`, one line. Fuzzing found that M-hybrid returned no model when it was offered one whose window the prompt
  already exceeded: a division by zero made every price NaN. The simulator never offers such a model. The input that failed is
  kept in `tests/testdata/fuzz/FuzzChoice/`.
- `experiments/actr/main.go` and `study.go`. Parallel workers now add their results in input order. Before, the ninth digit of an
  amount could differ between runs. `study.go` also gained the `memory` command.

A full rerun after the first change gives the same 29 result files: every count is equal, and amounts agree to the ninth digit
(`results/robustness/recheck.txt`, made by `scripts/compare_rows.py`). The recorded rows were not replaced.

`algorithms/router_parity_test.go` came later. It only exports reference prices for the router branch.
