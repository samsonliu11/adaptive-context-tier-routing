# Draft comment for #8533

Status: draft, not posted. Target: <https://github.com/vllm-project/semantic-router/issues/8533>.
Why a comment and not a new issue: the term belongs in the policy that #8533 owns, and #9894 is already changing the same estimates.

---

**The session policy does not price the chance that a session outgrows the model it moves to**

`Decide` scores each step on quality, tokens, cache, latency, friction and flapping. None of these knows the step's context window. In apply mode the policy also runs last, after the window tier hold proposed in #9261, so it can move a session to a model whose window holds this request but not the tool loop that follows. Protection then keeps the loop on that model, and the turn that no longer fits is refused with `400 context_length_exceeded`.

I tested one extra term offline: `loss × P(the loop's prompt growth exceeds window − prompt − output reserve)`. The probability comes from a fixed curve of 11 numbers, so it needs no new session state. The simulator replays 67,655 held-out requests of public coding-agent traces and 20 synthetic workloads. Its copies of `Decide`'s cost terms and `EvaluateCacheSwitch` match the code on `main` (56168028e) on 4,000 generated cases.

What it shows, with a loss of $0.50 per refused loop:

| Data | Refusals per 1,000 requests, without → with the term | Inference cost |
| --- | --- | --- |
| Synthetic, windows 32K to 1M | 29.6 → 13.1 | +35% |
| Traces, same made-up pool | 10.4 → 7.7 | +13% |
| Traces, Haiku 4.5 / Sonnet 5.6 | 3.34 → 3.33 | +0.4% |
| Traces, GPT-5.4 mini / GPT-5.4 | 0.75 → 0.75 | 0% |

So it helps where windows are tight, and does nothing at that loss where the narrow model already holds 200K or more. On the traces it only pays for itself if a refusal is worth more than about $1 in the made-up pool and about $5 with the Claude models, and nobody has measured that. I would not turn it on by default.

What I suggest is smaller: record the probability per action in the `session_policy` trace, next to the other terms, without scoring it. The curve could live in `priors_file` under its `calibration_id`. Replay could then compare it with the refusals that really follow. A weight, default 0, could come later if the numbers hold up.

Limits: this is a simulation with equal answer quality for every model and one trace source. It says nothing about task success, which is #5540's question.

Would you want this under #8533, as part of #9894, or not at all?
