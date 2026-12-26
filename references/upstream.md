# State of vllm-project/semantic-router

Read from GitHub on 2026-12-26. The router option is built on `main` at `16d403f32146c5a4401e2b9c313f95bdcc34b228`.
`main` has since moved by two commits to `24a5f170d8faed11d246464666c7f4b4210d9d0c`; neither touches a file the option
changes. v0.1 read the project at `56168028e` ([notes](../studies/v0.1/evidence/upstream.md)).

| Item | State | What it covers | Relation to this study |
| --- | --- | --- | --- |
| [#2973](https://github.com/vllm-project/semantic-router/issues/2973) | open epic | state, continuity and model switching in long sessions | the wider goal |
| [#8533](https://github.com/vllm-project/semantic-router/issues/8533) | open, accepted | session memory and the expected-utility session policy, shadow first | the policy this option adds a term to |
| [#8577](https://github.com/vllm-project/semantic-router/pull/8577) | merged 2026-12-11 | the session policy's utility, guardrails and Replay trace | extended by the option |
| [#9982](https://github.com/vllm-project/semantic-router/pull/9982) | merged 2026-12-25 | prices a move on the warm cache and the session's real loops | baseline I |
| [#10110](https://github.com/vllm-project/semantic-router/pull/10110) | merged 2026-12-26, in the base | optional: hands the rest of a tool loop to a cheaper model | not modelled; see below |
| [#9894](https://github.com/vllm-project/semantic-router/issues/9894) | open, assigned to PyExtreme | requests and tokens per instruction from the session's own records | would supply better inputs; not duplicated here |
| [#5540](https://github.com/vllm-project/semantic-router/issues/5540) | open research | whether switching at a compaction keeps an agent's success | decides what a refusal is worth beyond waiting |
| [#3377](https://github.com/vllm-project/semantic-router/issues/3377) | closed, completed | gates session switches on recent progress evidence | a hard rule the option keeps |
| [#9141](https://github.com/vllm-project/semantic-router/issues/9141) | open bug, P1, assigned to samsonliu11 | sessions bounced between 1M and 131K models | the failure that motivated v0.1 |
| [#9261](https://github.com/vllm-project/semantic-router/pull/9261) | open, tested at `79a3191b4`; head `8c5755750` since 2026-12-26 | output reserve in admission, widest-served tier hold | baseline B; tested together with the option |

## Facts taken from the code at the base commit

| Fact | Where, under `src/semantic-router/pkg` |
| --- | --- |
| A tool loop bound to a model that cannot hold it is refused | `extproc/session_selection_boundary.go`, `boundOwnerBudgetError` |
| Utility terms: quality, tokens, cache, latency, friction, hysteresis; none for a window | `sessionpolicy/policy.go`, `Terms` |
| Requests per instruction come from the session's recent records | `sessionpolicy/policy.go`, `loopRequests` |
| With a proxy tokenizer the Router refuses only beyond a margin over the window; within it the backend decides | `extproc/context_window_admission.go` |
| A decision with an `algorithm` cannot carry a ladder, so the session policy never narrows a workflow's or a Fusion's models | configuration validation; `extproc/session_policy_overflow_executor_test.go` tests the result |

## Dependencies and conflicts

- The option needs #8577 and #9982, both in the base. It needs nothing that is unmerged.
- It merges with #9261 without conflicts. At `79a3191b4` that pull request answers 500 to workflow and Fusion requests whose
  output limit leaves no eligible executor model, with the option on or off. Its commit `8c5755750` fixes this;
  [integration/README.md](../integration/README.md) has the runs.
- #10110's `handoff` moves a loop only when an operator configures it, and only to a model that can hold the request. The
  study keeps every loop on its first model, so its results do not cover a configured handoff.
