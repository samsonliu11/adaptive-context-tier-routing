# Draft feature request

Status: draft, not posted. Use it only if the maintainers ask for a separate issue; otherwise the comment on #8533 replaces it.
It follows `.github/ISSUE_TEMPLATE/001_feature_request.yaml`. Implementation waits for `accepted` and one `wg/*` label.

**Title:** `[Feature] Record the chance that a tool loop outgrows each step's context window in the session policy trace`

### Goal

The session policy decides, per instruction, whether a session keeps its model. Its score has no term for the context window. A move can therefore pick a model that holds this request but not the tool loop that follows. Protection keeps the loop on that model, and the router refuses the turn that no longer fits with `400 context_length_exceeded`.

Show that chance for every step the policy scores, so that a deployment can see whether it matters before anything routes on it.

How this relates to open work:

- **#9261** filters by output reserve and holds a session on the widest window that served it. It runs before the session policy, and the policy can override it. This proposal adds what the policy lacks and does not change the hold.
- **#5540** asks whether a switch at a compaction keeps an agent's success. This is about refusals and cost, not success.
- **#9894** estimates requests and tokens per instruction in the same function. The two should share one estimate of a loop's growth.

### Proposed Workgroup

MoM & Routing

### Scope

1. A step carries its model's `context_window_size` and the request's output reserve.
2. The priors file may hold a growth curve: the share of tool loops whose prompt grows by more than 1K, 2K, 4K, … 1M tokens. Without one, nothing is recorded.
3. The `session_policy` trace shows, per action, the chance that the loop outgrows the step's window.
4. A script that builds the curve from recorded sessions, counts only.

### Non-goals

- No change to any route, default, lock, filter or release. The value is recorded and not scored.
- No new session state.
- No weight for the term. If the recorded values predict refusals, a weight with default 0 is a separate proposal.
- No revival of `model_switch_gate`, and no change to the tier hold of #9261.

If a weight follows later: it ranks only candidates that already passed the window, capability and policy filters, it never overrides a tool-loop or provider-state lock, a model without a price is never chosen to save money, and 0 reproduces today's scores exactly.

### Completion signal

- Replay shows the chance per action for apply and observe mode.
- On held-out recorded sessions, the script reports predicted against observed overflow by bin.
- A test shows that every route and score is unchanged with and without the curve.

### Evidence so far

An offline simulation on 67,655 held-out requests of public agent traces and 20 synthetic workloads, with upstream's cost terms reproduced on 4,000 of 4,000 cases:

- **The forecast is usable.** On held-out traces it predicts 3.2% overflow and 2.2% (95% interval 1.7 to 2.8) happens.
- **Scoring it helps in some pools only.** At equal protection, it costs 18% less than holding the widest tier on a made-up pool with windows from 32K, and the same with Haiku 4.5 and Sonnet 5.6. With GPT-5.4 mini and GPT-5.4 it never holds as much.
- **On the traces, routing afresh is cheapest** unless a refused loop is worth more than about $1 in the made-up pool and about $5 with the Claude models. That is why defaults should stay.

Not verified: behaviour inside the router, task success, other trace sources, and what a refused loop costs a user.
