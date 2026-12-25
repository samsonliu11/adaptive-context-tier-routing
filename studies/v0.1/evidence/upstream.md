# State of vllm-project/semantic-router

Read on 2026-12-25 from GitHub and from a clone of `main` at `56168028e7a9b2c8123d0847b862d2cf24d79b65`
(committed 2026-12-25T16:05:57Z). Nothing was written to GitHub.

| Item | State | What it covers |
| --- | --- | --- |
| [#2973](https://github.com/vllm-project/semantic-router/issues/2973) | open epic, Agentic & Context | long-session state, continuity and model switching |
| [#3377](https://github.com/vllm-project/semantic-router/issues/3377) | closed | a gate on session switches from recent progress evidence |
| [#5540](https://github.com/vllm-project/semantic-router/issues/5540) | open, accepted, unassigned, Evaluation & Quality | whether a switch at a compaction keeps a coding agent's *success* |
| [#6742](https://github.com/vllm-project/semantic-router/issues/6742), [#6743](https://github.com/vllm-project/semantic-router/pull/6743) | in `main` | cache-switch economics: remaining turns, rewrite cost, 300 s cache life |
| [#8533](https://github.com/vllm-project/semantic-router/issues/8533) | open, accepted, MoM & Routing | session memory and the expected-utility session policy |
| [#9981](https://github.com/vllm-project/semantic-router/issues/9981), [#9982](https://github.com/vllm-project/semantic-router/pull/9982) | merged 2026-12-25 | the policy prices the warm cache and the session's own request count |
| [#9894](https://github.com/vllm-project/semantic-router/issues/9894) | open, accepted, assigned to PyExtreme | token estimates per instruction from the session's records |
| [#9141](https://github.com/vllm-project/semantic-router/issues/9141) | open bug, P1, assigned to samsonliu11 | sessions bounced between 1M and 131K models |
| [#9261](https://github.com/vllm-project/semantic-router/pull/9261) | open, changes requested, head `79a3191b4` | output reserve in admission, and the widest-served tier hold |

What the simulator takes from the code at that commit:

| Fact | Where |
| --- | --- |
| A bound tool loop that outgrows its model is refused with `400 context_length_exceeded` | `pkg/extproc/session_selection_boundary.go`, `boundOwnerBudgetError` |
| The session policy's cost terms and default weights | `pkg/sessionpolicy/policy.go`, `Decide`, `DefaultParams` |
| The policy has no term for a window or for overflow | `Terms` in the same file |
| Requests per instruction: the mean of the last eight, drawn to five with weight four | `loopRequests` in the same file |
| A record adds up the prompt tokens of its requests, so growth within a loop is not stored | `Memory.Served`, `pkg/sessionpolicy/memory_update.go` |
| Priors load from a file with a calibration ID | `pkg/sessionpolicy/priors.go`, `priors_file` |
| The cache-switch rule | `EvaluateCacheSwitch` in `pkg/selection` |

`tests/upstream/` holds the two test files that dumped 2,000 decisions each from upstream's own functions. The
simulator's copies of those functions reproduce all 4,000.
