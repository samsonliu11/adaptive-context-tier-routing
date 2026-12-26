# Router option `overflow_risk`

An optional term for the session policy of [vLLM Semantic Router](https://github.com/vllm-project/semantic-router). It
prices the chance that a tool loop outgrows the model it starts on. The option is off by default. It exists as three local
commits on `16d403f32146c5a4401e2b9c313f95bdcc34b228`, published here as patches. They are not merged and have not been proposed
upstream.

**Recommendation: shadow mode only.** At the measured cost of a refusal, about $0.17, the study found no gain from letting
the term route ([report](../report/report.en.md)).

## Apply the patches

```
git clone https://github.com/vllm-project/semantic-router && cd semantic-router
git checkout 16d403f32146c5a4401e2b9c313f95bdcc34b228
git am /path/to/integration/patches/*.patch
```

## Modes

| `overflow_risk.mode` | Computes | Changes routing |
| --- | --- | --- |
| `disabled`, the default | nothing | no |
| `shadow` | the chance, its price and the choice it would lead to, recorded in Replay | no |
| `apply` | the same | only if the session policy's own `mode` is `apply` too |

The term is the policy O-netloss of the study: chance × max(0, loss − what the compacted history saves). The chance comes
from a growth curve, not from the more accurate logistic forecast, because the logistic one did not route better.
Hard constraints are untouched. The term only ranks models that already passed them, and the policy's dwell and switching
rules stay in force.

`loss_usd` has no default, since it decides the outcome. The documentation in patch 1 and 3 explains every key.

## What was tested

Real request handlers, scripted decision answers and deterministic mock backends.

| Question | Test | Result |
| --- | --- | --- |
| Do `disabled`, `shadow`, and `apply` under an observing policy leave status, headers, body, backend calls and stored memory as they were? | `TestTheOverflowRiskThroughTheGateway`: 2 adapters × 3 APIs × buffered and streamed × 2 backend formats | 24 of 24 cases the same |
| Does `apply` do what it should? | same test: a long instruction moves to the wide model and its loop completes; on the narrow model it ends in 400 | 24 of 24 |
| Do sessions stay apart? | `TestConcurrentSessionsKeepTheirOwnOverflowRisk`, 24 at once, with the race detector | pass, no race |
| Do workflows, paused workflows and Fusion quorums keep their models? | `TestTheOverflowRiskLeavesExecutorsTheirModels` | see below |
| Does the router price like the study? | 60 decisions exported by `algorithms/router_parity_test.go` | equal within 2e-5 × (1 + loss) |

### Whole `pkg/extproc` suite

<!-- suites -->
| Tree | Tests | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: | ---: |
| `main` | 2,911 | 2,906 | 2 | 3 |
| `main` + #9261 | 2,947 | 2,942 | 2 | 3 |
| `main` + this option | 2,916 | 2,911 | 2 | 3 |
| `main` + #9261 + this option | 2,952 | 2,946 | 3 | 3 |
<!-- end -->

Two tests fail on unmodified `main` on this machine as well, for reasons outside this work:
`TestFallbackHTTPDispatchTrustsTheBackendCA` needs a TLS root the machine does not trust, and
`TestRoutingSessionMatchesExtProcAdapter` compares gzip bytes that Go 1.27 writes differently.

### Together with pull request #9261

The option merges with #9261 (head `79a3191b4`) without conflicts. That head has a fault of its own, found in separate work:
its output-reserve filter can remove every model of a workflow or a Fusion, which then answers 500. The runs below send each
executor a request with a 128K output limit.
The pull request has since fixed this in `8c5755750`. The column "with its fix" was run on exactly that code.

<!-- executors -->
| Last request of | `main` + this option | + #9261 | + #9261 with its fix | + #9261, session learning off |
| --- | ---: | ---: | ---: | ---: |
| workflow, role model | 200 | 500 | 200 | 500 |
| workflow, final model | 200 | 500 | 200 | 500 |
| Fusion quorum | 200 | 500 | 200 | 500 |
| paused workflow | 200 | 200 | 200 | 500 |
| paused dynamic workflow | 200 | 200 | 200 | 500 |
<!-- end -->

The option neither causes nor hides this. The result is the same in all its modes. Session learning as a whole does hide
one variant: a paused workflow resumes with it on, and fails without it (last column).

## Cost of a decision

<!-- bench -->
| Mode | Median, µs | Bytes | Allocations |
| --- | ---: | ---: | ---: |
| `disabled` | 6.2 | 3,016 | 15 |
| `shadow` | 9.5 | 4,528 | 25 |
| `apply` | 9.6 | 4,528 | 25 |
<!-- end -->

One instruction on a five-step ladder, median of 15 runs on a laptop with other work running.

## Limits

- One machine, mock backends, no Envoy, no production traffic. This validates shadow mode in the Router's code. It is not a
  production deployment, and it does not show that `apply` is safe for users.
- Tested at one upstream commit, named above. `main` has moved since.
- The built-in growth curve comes from one public dataset of coding sessions. Other work needs its own `growth` points.
- The option does not know about #10110's optional `handoff`, which can move a loop to a cheaper model midway.
- The token estimate may be off by the proxy tokenizer's margin. Within that margin the backend decides on a refusal, not
  the Router.

## Reproduce

`scripts/test_router.sh TREE NAME integration/logs` builds one tree and writes its logs. For the last column above, apply
`logs/executors-combined-nolearning.diff` to the test first. `scripts/router_tables.py` turns the
logs into the tables in `results/` and in this file.
