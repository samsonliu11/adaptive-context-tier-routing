# Integration proposal: record the overflow risk in shadow mode

Status: not submitted. Written for the owners of [#8533](https://github.com/vllm-project/semantic-router/issues/8533).

**Ask.** Let the session policy record, per step of a ladder, the chance that the coming tool loop outgrows the step's window.
Do not route on it. Decide later from recorded chances and real refusals.

**Why.** The policy's utility has no term for a window. A request that fits now can start a loop that will not fit, and the
loop's model is then fixed. Nothing in Replay shows today how often a choice carries that risk.

**Why not route on it now.** In 757,431 recorded requests, the wait after a compaction inside a loop is worth about $0.17 at
the policy's own price of time. At that value no tested policy was measurably cheaper than stateless routing at list prices.
The main policy broke even at $5.03 per refusal on Claude prices and $24.59 on GPT prices. What a refusal does to the task
itself is unknown; that is [#5540](https://github.com/vllm-project/semantic-router/issues/5540)'s question.

## The change

```yaml
session_policy:
  enabled: true
  overflow_risk:
    mode: shadow     # disabled (default), shadow or apply
    loss_usd: 0.17   # what a refused loop costs beyond its tokens
```

- One new file in `pkg/sessionpolicy`, a call in `policy.go`, configuration, schema, CLI model, documentation, tests.
- One new optional object in the Replay trace: chance, price and the choice they would lead to.
- No new session state, no new model call, no change to hard constraints or protection.
- About 3 µs and 1.5 KB of allocations per instruction on a laptop.

It could be split: recording first, `apply` only if the recorded data supports it. `apply` can also be left out.

## Evidence

| Claim | Where |
| --- | --- |
| `disabled`, `shadow`, and `apply` under an observing policy change no response, backend call or stored memory: 24 of 24 combinations | [README.md](README.md) |
| No new failure in the `pkg/extproc` suite against `main` | [README.md](README.md) |
| No conflict with #9261. That head's own fault with workflows and Fusion stays the same with the option on or off | [README.md](README.md) |
| Costs, forecasts, break-even values, failure cases | [report](../report/report.en.md) |

## What shadow data should answer

1. Does the recorded chance match how often loops are refused? The study's curve comes from one public dataset of coding sessions
   and understates the largest risks.
2. How often would the choice change at the operator's own prices?
3. What does a refusal cost a user? Without that number `apply` has no sound setting.

## Known limits

- Simulated costs at list prices, equal answer quality, mock backends, no production traffic.
- The option uses the growth curve. The logistic forecast is more accurate but did not route better.
- It does not know about the mid-loop `handoff` of #10110.
- Requests per instruction are #9894's subject. This change does not touch them and would gain from them.
