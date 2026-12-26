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

After the second freeze no frozen file changed. Check with:

    shasum -a 256 -c evidence/freeze-followup.sha256

`algorithms/router_parity_test.go` came later. It only exports reference prices for the router branch.
