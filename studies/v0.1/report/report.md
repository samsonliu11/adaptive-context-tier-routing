# Cost-Aware Context-Tier Routing for Long-Running LLM Agent Sessions

An offline study for `vllm-project/semantic-router`. 25 December 2026. Simulation only: no model was called, and nothing here was run inside the router.

## Abstract

A router that keeps a long agent session on the widest context window it has used protects the session from being cut off, but may pay for a wide model long after the session needs one. This study asks whether a cost-aware rule for letting go does better. It compares thirteen policies on twenty synthetic scenarios and on public agent traces (67,655 held-out requests), under a plan frozen before the held-out runs. The outcome is inference cost plus an assumed loss *K* for each *forced compaction*: a tool loop that outgrows its model and is refused.

**Holding a tier is insurance, and on real traces it is usually overpriced.** At *K* = $0.50, routing every request afresh has the lowest objective in all three trace pools. Holding the widest served tier, as pull request #9261 does, costs 8% to 40% more. It breaks even only when a forced compaction costs about $5 (Claude Haiku 4.5 and Sonnet 5.6), $45 (GPT-5.4 mini and GPT-5.4) or $3 (a made-up pool of four windows from 32K to 1M).

**If the insurance is wanted, pricing it is cheaper than holding.** Adding one term to the router's existing session policy, the chance that the coming tool loop outgrows a model's window times its loss, gives the same protection as the widest tier for less in the made-up pool: 29% less on synthetic sessions, 18% less on the traces. With the Claude models it costs the same, and with the GPT models it never holds as much. The term needs no new session state.

**A more elaborate policy was not worth it.** The planned proposal, a regret-bounded release rule with a proven worst-case factor, met its cost and safety criteria but did not beat the one-term version. On the example session that motivated the work, neither saves anything.

The recommendation is to leave every default alone and to record the overflow chance in the session policy's trace first. *K*, equal answer quality and the refusal model are assumptions, and the benefit of a stable window to a client that plans around it is not measured.

## 1. Problem

A router that serves an agent session from several models faces windows of different sizes: 32K, 128K, 256K, 1M tokens. Wider models usually cost more per token. A session's prompt grows, then drops when the client compacts it, starts a new task or resets. Take a session whose prompts run 180K, 90K, 20K and 2K tokens. Should the router keep paying for the 256K model once 2K tokens would fit anywhere?

Pull request [#9261](https://github.com/vllm-project/semantic-router/pull/9261) answers yes. It holds a session on the widest window that has served it, for 24 hours. That fixes [#9141](https://github.com/vllm-project/semantic-router/issues/9141), where sessions bounced between a 1M and a 131K model. It leaves a question open, which the pull request itself raises: a session may stay on the costlier model long after it needs to.

Moving down is not free either:

- **The prompt cache is lost.** The new model writes the whole prompt again, at 10 to 50 times the price of reading it on the pools studied here.
- **The session may outgrow the new window.** The router keeps a tool loop on the model that started it. If the loop outgrows that model, the router refuses the request with `400 context_length_exceeded`, and the client has to compact its history. This report calls that a *forced compaction*.

A smaller prompt can mean several things, and the router sees only some of them:

| What happened | What the router sees | What it means for the tier |
| --- | --- | --- |
| Client compaction | prompt falls by more than half, new prefix | the demand may stay low for a while, then grows again |
| Short dip (side call, title, subagent) | a small prompt without a parent, or another session | ignore it |
| Truncated history | smaller prompt, prefix partly kept | like a compaction |
| Server-side continuation (`previous_response_id`) | a small request with a large stored history | the stored history counts toward the window |
| Provider-bound state | content only one model can read | hard lock, never moved for cost |
| Active tool loop | tool results at the end of the prompt | hard lock while protection is on |
| New user instruction | a user message at the end | the only point where a voluntary move is considered |
| Failure and recovery | candidate not eligible | leave because it is infeasible, not to save |
| Cache-preserving continuation | same prefix, small addition | staying is cheap |
| Explicit reset or release header | trusted signal | drop the session state |

### What already exists

The study starts from `main` at `56168028e`. [evidence/upstream.md](../evidence/upstream.md) lists the code it relies on.

| Work | What it decides | What it leaves out |
| --- | --- | --- |
| [#9261](https://github.com/vllm-project/semantic-router/pull/9261), open | a floor on the window: the widest that served the session | when to let go, and what holding costs |
| Session policy ([#8533](https://github.com/vllm-project/semantic-router/issues/8533), #8577, #8749, #9982), merged | whether to keep or change model per instruction, in USD | any term for the window or for outgrowing it |
| Cache-switch economics ([#6743](https://github.com/vllm-project/semantic-router/pull/6743)), merged | whether a switch pays back in three turns | overflow |
| [#5540](https://github.com/vllm-project/semantic-router/issues/5540), open research | whether a switch at a compaction keeps the agent's *success* | cost; this study measures cost and assumes equal quality |
| [#2973](https://github.com/vllm-project/semantic-router/issues/2973), open epic | governance of long sessions | the specific policy |
| [#3377](https://github.com/vllm-project/semantic-router/issues/3377), closed | a gate on progress evidence | not revived here |

The gap is narrow: **the session policy already prices a move in dollars, but it does not price the chance that the session outgrows the model it moves to.**

## 2. Model

A session is a sequence of requests. Request *i* has an estimated prompt of *pᵢ* tokens and an output reserve *ρᵢ*. Candidate *m* has window *Wₘ* and prices for input, cache read, cache write and output. *vₘ* is how much of the prompt model *m* still holds in its cache.

**Hard constraints** define the feasible set *Fᵢ*. A candidate is in it only if

1. *pᵢ + ρᵢ ≤ Wₘ*,
2. policy, capability and safety rules allow it,
3. its provider is up, and
4. no lock binds the request to another model.

Policies choose inside *Fᵢ*. Cost can rank its members and can never add one. If *Fᵢ* is empty, the router behaves as today.

**Objective.** The brief's starting point was `m* = argmin αC + βL + γR + δS`. Its weights have no natural scale, it looks at one request only, and it could trade feasibility for cost. All terms here are in USD, so the weights disappear:

> minimise Σᵢ (inference cost + 0.002 USD per second of cold prefill) + *K* × (forced compactions)

- Inference cost includes the cache writes a switch causes. That is the switching cost *S*; charging it again would count it twice.
- 0.002 USD per second is upstream's own weight.
- ***K* is the one number nobody has measured**: what a forced compaction costs the user beyond its tokens, such as lost detail and extra turns. The study sweeps it from $0 to $5 and uses $0.50 where a single value is needed. For scale, upstream values a whole solved instruction at $1 by default.

*J* below is inference cost plus *K* × forced compactions; the latency term only enters decisions.

**Missing evidence.** Every fallback is the cautious one:

| Missing | Behaviour |
| --- | --- |
| Price of a candidate | it is never the target of a move made to save money |
| Price of the model in use | stay |
| Latency data | the term is equal for all, so it drops out |
| Session memory (evicted, expired, untrusted) | route like a new session |
| Growth curve | the risk term is zero, and the policy is upstream's |

## 3. Policies

All policies face the same constraints and see only past receipts. Two reference policies come from upstream's code and reproduce it on 4,000 of 4,000 generated cases.

| Name | Rule at a point where a move is allowed |
| --- | --- |
| Stateless | cheapest feasible candidate by list price, decided afresh |
| **A** widest-served (#9261) | cheapest feasible candidate at least as wide as the widest that served the session |
| B most recently served | as A, with the last window instead of the widest |
| C minimum feasible window | the smallest window that fits |
| D cheapest next request | lowest estimated cost of this request, cache included |
| U payback (upstream) | move if three turns' savings cover the cache rewrite |
| V utility (upstream) | session policy's cost terms, equal quality |
| **W** utility + overflow risk | V plus one term, below |
| E hysteresis | move down after 4 requests in a row that fill at most 70% of a cheaper window, and not within 8 requests of a switch |
| F rolling window | hold the largest prompt of the last 4 requests |
| G quantile reservation | reserve the median growth of a tool loop above the prompt |
| H value of computation | simulate futures only if a cheap bound says a move could pay; move if the median net saving is positive |
| **I** regret-bounded release | W's risk term, plus an account of what staying has cost |

### W: price the overflow risk

At a new instruction, the prompt will grow through the coming tool loop by an unknown amount *G*. *W* adds, for each candidate,

> loss × P(*G* > *Wₘ* − *p* − *ρ*)

to upstream's cost terms. The probability comes from a survival curve of loop growth: 11 numbers measured on development sessions, the share of loops that grow by more than 1K, 2K, 4K, … 1M tokens. The simulator also mixes in the session's last eight loops; section 6.3 shows that this is unnecessary.

```
W(request, candidates, held):
  if a lock binds the request: return held
  F = feasible and priced candidates          # held unpriced -> return held
  n = expected requests of this instruction    # upstream: last 8, drawn to 5
  for m in F:
    U[m] = n * warm_cost(m, p)                 # upstream
         + rewrite(m, p - cached[m])           # upstream
         + latency + friction + flap penalty   # upstream
         + loss * survival(W[m] - p - reserve) # new
  best = argmin U
  if held not in F: return best
  if upstream's dwell, switch-rate or margin guard refuses: return held
  return best
```

### I: release after regret

*I* asks when to stop paying for a wide window. This is ski rental: keep renting (stay) or buy (pay the cache rewrite once). It keeps, per candidate, the excess already paid for not being there.

```
I(request, candidates, held):
  if held is infeasible: return argmin over F of rewrite + n * warm_cost + risk
  for m in F, m != held:
    rate = warm_cost(held) - warm_cost(m);  extra = risk(m) - risk(held)
    move = rewrite(m) - rewrite(held if cold) + friction
    if extra < 0:                              # m is safer: move up if it pays now
      gain[m] = n * rate - extra - move
    else:                                      # m is cheaper: move down on regret
      net = rate - extra / n;  move += P(return) * rewrite(held)
      theta = lambda if horizon * net >= move else 1 / lambda
      gain[m] = horizon * net - move  if net > 0 and account[m] >= theta * move
  return the candidate with the largest positive gain, else held
after each request:
  account[m] = max(0, account[m] + paid - cost_on(m))   # reset when m would not fit, or on a switch
```

**What the account guarantees.** Take two models, no risk term, and a stretch of requests that both can serve. Let *M* be the full price of leaving and coming back, and suppose the cache of the model left behind has expired. Moving when the account reaches *θM* costs at most (1 + 1/λ) times the best choice for that stretch, in excess of the narrow model's cost. If the forecast is right, the factor is 1 + λ.

*Proof.* Let *E* be the total excess of staying through the stretch. The optimum pays min(*E*, *M*). If *E* < *θM*, the policy never moves and pays *E*. For θ = λ ≤ 1 that is at most the optimum. For θ = 1/λ it is at most *M*/λ against an optimum of at least min(*E*, *M*). If *E* ≥ *θM*, the policy pays (θ + 1)*M*, up to one request's excess. For θ = 1/λ the optimum is *M*, so the ratio is 1 + 1/λ. For θ = λ the optimum is at least λ*M*, so the ratio is (1 + λ)/λ = 1 + 1/λ. A right forecast that moving pays means *E* ≥ *M* and θ = λ, giving 1 + λ; a right forecast that it does not pay means the policy stays, which is optimal. ∎

This is the known result for ski rental with predictions [2, 3], applied to a context tier. The simulator's test finds a worst excess ratio of 2.70 at λ = 0.5, under the bound of 3.

**From Jev-BAH** [18] the study borrows one idea: spend effort on a decision only when it can pay. *H* applies it literally. *W* and *I* apply it in a simpler way: they decide only at a new instruction or an unlocked turn, and with a closed formula.

**Novelty.** None is claimed. Among the works in section 8, the search found no router that prices the chance of a tool loop outgrowing its window, but it was not systematic.

## 4. Method

**Workloads.** Twenty synthetic scenarios, 1.36 million held-out requests in the 18 that share a pool, and public agent traces [17]: 336 sessions with 93,994 requests, Apache-2.0, token counts and timing only. The traces are split by hashed session ID: 30% for design and tuning (26,339 requests), 70% held out (67,655).

**Prices.** Three made-up pools, and three with vendor prices read on the day ([pricing.md](../references/pricing.md)). *S-mono* has four windows, 32K to 1M, at $0.10 to $2.00 per million input tokens.

**Regime.** A tool loop stays on its model, as upstream does with protection on. A refused request makes the client compact to a 28K-token summary, through a routed summary call. Section 6.4 drops the lock.

**Procedure.** Policies were designed and tuned on development data. The [analysis plan](../PREREGISTRATION.md) and the code were then hashed, and only after that did any policy run on held-out sessions. Intervals are 95% cluster bootstrap intervals over sessions or seeds (10,000 resamples). Tests are paired sign-flip permutations with Holm's correction over the 16 confirmatory tests.

**Checks.** Unit tests cover cost arithmetic, hard constraints, causality (a policy's choice does not change when the future does), the oracle against exhaustive search, disjoint splits, missing prices and agreement with upstream's functions. No run violated a hard constraint.

**Simulated, measured, assumed.** Costs, forced compactions and latency are simulated. Decision time, memory and throughput are measured. *K*, equal answer quality and the 32K output reserve are assumed.

## 5. Preregistered results

| Test | Comparison | Data | Estimate [95% interval] | Holm p |
| --- | --- | --- | ---: | ---: |
| P1 | *I* / *A*, cost | Synthetic, S-mono | 0.890 [0.874, 0.905] | 0.0008 |
| P1 | *I* / *A*, cost | Traces, S-mono | 0.823 [0.736, 0.923] | 0.0072 |
| P1 | *I* / *A*, cost | Traces, Haiku 4.5 / Sonnet 5.6 | 0.937 [0.906, 0.964] | 0.0008 |
| P1 | *I* / *A*, cost | Traces, GPT-5.4 mini / GPT-5.4 | 0.824 [0.748, 0.912] | 0.0008 |
| P2 | *I* − *A*, forced per 1,000 | Synthetic, S-mono | −7.78 [−8.09, −7.47] | – |
| P2 | *I* − *A*, forced per 1,000 | Traces, S-mono | −0.49 [−1.41, +0.32] | – |
| P2 | *I* − *A*, forced per 1,000 | Traces, Haiku 4.5 / Sonnet 5.6 | +0.40 [+0.17, +0.69] | – |
| P2 | *I* − *A*, forced per 1,000 | Traces, GPT-5.4 mini / GPT-5.4 | +0.16 [+0.06, +0.28] | – |
| P3 | *W* − *V*, forced per 1,000 | Synthetic, S-mono | −16.48 [−16.79, −16.17] | 0.0008 |
| P3 | *W* − *V*, forced per 1,000 | Traces, S-mono | −2.69 [−3.49, −1.94] | 0.0008 |
| P3 | *W* − *V*, forced per 1,000 | Traces, Haiku 4.5 / Sonnet 5.6 | −0.01 [−0.05, 0] | 1 |
| P3 | *W* − *V*, forced per 1,000 | Traces, GPT-5.4 mini / GPT-5.4 | 0 [0, 0] | 1 |
| P4 | *I* / *W*, objective | Synthetic, S-mono | 0.996 [0.993, 1.000] | 0.19 |
| P4 | *I* / *W*, objective | Traces, S-mono | 0.985 [0.966, 1.000] | 0.38 |
| P4 | *I* / *W*, objective | Traces, Haiku 4.5 / Sonnet 5.6 | 1.003 [1.001, 1.006] | 0.03 |
| P4 | *I* / *W*, objective | Traces, GPT-5.4 mini / GPT-5.4 | 1.000 [0.998, 1.003] | 1 |
| P5 | *I* / stateless, objective | Synthetic, S-mono | 0.906 [0.898, 0.914] | 0.0008 |
| P5 | *I* / stateless, objective | Traces, S-mono | 1.057 [1.039, 1.081] | 0.0008 |
| P5 | *I* / stateless, objective | Traces, Haiku 4.5 / Sonnet 5.6 | 1.009 [1.004, 1.018] | 0.0008 |
| P5 | *I* / stateless, objective | Traces, GPT-5.4 mini / GPT-5.4 | 1.003 [1.001, 1.005] | 0.03 |

P2's limit was one extra forced compaction per 1,000 requests, so it holds in all four cells.

- **P1, P2 hold.** *I* is cheaper than widest-served everywhere, without forcing meaningfully more compactions.
- **P3 holds in two of four cells.** The risk term cuts forced compactions sharply where the narrow windows are tight. With real vendor windows of 200K and more, a loss of $0.50 changes almost nothing.
- **P4 fails.** *I* is not better than *W*. Its accounts and forecasts do not earn their complexity.
- **P5 goes against the proposal on real traces.** At *K* = $0.50 the stateless policy has the lower objective in all three trace cells.

The plan's rule was: if P1 to P3 hold and P4 fails, propose the smaller change *W*. P3 holds only in part, and P5 is negative on real traces. So this report recommends *W* only as an opt-in, starting with observation (section 7).

![Cost against forced compactions](../figures/fig1_cost_risk_frontier.png)

### All policies on held-out data

Cost in USD, and forced compactions per 1,000 requests.

| Policy | Synthetic S-mono: cost | forced | Traces S-mono: cost | forced | Haiku / Sonnet: cost | forced | GPT-5.4: cost | forced |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Stateless | 20,908 | 35.96 | 1,337 | 10.94 | 1,992 | 3.36 | 2,286 | 0.75 |
| **A** widest-served | 36,976 | 19.83 | 1,878 | 8.13 | 2,150 | 2.87 | 2,781 | 0.59 |
| B most recent | 36,784 | 19.93 | 1,870 | 8.34 | 2,150 | 2.87 | 2,781 | 0.59 |
| C minimum window | 20,795 | 36.07 | 1,337 | 10.94 | 1,992 | 3.36 | 2,286 | 0.75 |
| D cheapest next request | 21,962 | 33.71 | 1,353 | 10.78 | 1,997 | 3.34 | 2,302 | 0.75 |
| U payback | 21,910 | 33.72 | 1,347 | 10.86 | 2,020 | 3.24 | 2,286 | 0.75 |
| V utility | 23,849 | 29.62 | 1,388 | 10.38 | 1,996 | 3.34 | 2,291 | 0.75 |
| **W** utility + risk | 32,302 | 13.14 | 1,572 | 7.69 | 2,005 | 3.33 | 2,291 | 0.75 |
| E hysteresis | 22,875 | 31.09 | 1,419 | 10.15 | 2,009 | 3.28 | 2,300 | 0.75 |
| F rolling window | 22,296 | 32.34 | 1,412 | 10.41 | 2,032 | 3.31 | 2,323 | 0.75 |
| G quantile | 32,646 | 18.47 | 1,465 | 10.17 | 2,089 | 3.06 | 2,346 | 0.72 |
| H value of computation | 24,472 | 23.43 | 1,379 | 10.32 | 2,017 | 3.21 | 2,359 | 0.69 |
| **I** release | 32,893 | 12.05 | 1,546 | 7.64 | 2,014 | 3.27 | 2,292 | 0.75 |

Other outcomes on the S-mono traces. Latency is simulated. The last column is the share of requests served before a session has spent $10.

| Policy | USD per completed session | Switches per 1,000 | Switches back within 10 requests, per 1,000 | USD lost to cache rewrites | Seconds per request | Within budget |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stateless | 2.08 | 4.51 | 0.43 | 23 | 18.36 | 85.7% |
| **A** widest-served | 2.93 | 4.11 | 0.00 | 23 | 18.38 | 82.2% |
| B most recent | 2.91 | 3.93 | 0.03 | 22 | 18.38 | 82.5% |
| C minimum window | 2.08 | 4.51 | 0.43 | 23 | 18.36 | 85.7% |
| D cheapest next request | 2.11 | 6.31 | 1.20 | 27 | 18.36 | 85.2% |
| U payback | 2.10 | 4.15 | 0.19 | 23 | 18.36 | 85.7% |
| V utility | 2.16 | 3.65 | 0.15 | 23 | 18.36 | 85.2% |
| **W** utility + risk | 2.45 | 3.93 | 0.06 | 30 | 18.38 | 82.1% |
| E hysteresis | 2.21 | 3.49 | 0.06 | 22 | 18.36 | 85.3% |
| F rolling window | 2.20 | 7.23 | 1.37 | 32 | 18.37 | 84.8% |
| G quantile | 2.28 | 5.13 | 0.49 | 28 | 18.37 | 83.6% |
| H value of computation | 2.15 | 4.51 | 0.34 | 23 | 18.36 | 85.5% |
| **I** release | 2.41 | 5.32 | 0.07 | 34 | 18.38 | 83.0% |

*C*, the smallest window that fits, behaves like the stateless policy when narrow is cheap. Where the widest model is the cheapest, it costs 3.3 to 9.0 times as much as every other policy.

## 6. What drives the result

### 6.1 The value of a compaction decides everything

![Objective against K](../figures/fig2_loss_sweep.png)

The break-even *K* is the loss per forced compaction above which a policy beats the stateless one:

| Break-even *K*, USD | **A** widest-served | **W**, loss $0.50 | **I**, loss $0.50 |
| --- | ---: | ---: | ---: |
| Synthetic, S-mono | 0.73 [0.71, 0.76] | 0.37 [0.36, 0.38] | 0.37 [0.36, 0.38] |
| Traces, S-mono | 2.85 [2.07, 3.64] | 1.07 [0.87, 1.34] | 0.94 [0.79, 1.11] |
| Traces, Haiku 4.5 / Sonnet 5.6 | 4.80 [3.74, 6.67] | 6.55 [below 0, 13.28] | 3.67 [1.83, 8.41] |
| Traces, GPT-5.4 mini / GPT-5.4 | 45.04 [36.97, 58.71] | never holds more | never holds more |

On real traces, holding a tier is insurance that costs dollars per compaction avoided. For the OpenAI pool, widest-served pays about $45 for each. *W* and *I* avoid that by not holding there.

Two cautions. First, "loss" does not act like a true price: told *K* = $1 or $2 on the Haiku and Sonnet pool, *W* spends more than it saves (J is 1.08 and 1.09 times stateless). Second, a forced compaction also makes later prompts shorter and so cheaper, which flatters policies that overflow often.

### 6.2 At equal protection

Exploratory, chosen after seeing the results. Cost of each policy, tuned to force as many compactions as widest-served does, relative to widest-served:

| Data | Forced per 1,000 under *A* | **W** | **I** | G quantile |
| --- | ---: | ---: | ---: | ---: |
| Synthetic, S-mono | 19.83 | 0.71 [0.70, 0.72] | 0.71 [0.70, 0.72] | 0.86 [0.85, 0.87] |
| Traces, S-mono | 8.13 | 0.82 [0.75, 0.89] | 0.81 [0.74, 0.88] | 0.93 [0.86, 0.99] |
| Traces, Haiku 4.5 / Sonnet 5.6 | 2.87 | 1.00 [0.97, 1.02] | 0.99 [0.97, 1.02] | 0.99 [0.96, 1.02] |
| Traces, GPT-5.4 mini / GPT-5.4 | 0.59 | out of reach | out of reach | 0.92 [0.86, 0.98] |

*W* gives the same protection for 29% and 18% less with the made-up S-mono pool, whose windows start at 32K, and for the same price on Haiku and Sonnet. On the OpenAI pool no loss up to $5 makes it hold as much as widest-served.

### 6.3 Which parts matter

![Ablation](../figures/fig5_ablation.png)

- **The risk term carries the effect.** Removing any other part of *I* moves the objective by at most 1.4% in the primary cells. Removing the risk term raises it by 6.9% on synthetic sessions and *lowers* it by 4.4% on S-mono traces, in line with P5.
- **No new session state is needed.** *W* with only the fixed curve is as good as with the session's own loops. The objective differs by −1.6% to +0.3% over 12 settings (exploratory).
- **The curve must fit the workload.** With the synthetic curve on the traces, or the other way round, *W* moves along the frontier: on S-mono traces from $1,572 and 7.7 forced per 1,000 to $1,892 and 2.0. Without a curve it falls back to upstream's policy.
- **Better cache knowledge adds little.** Telling policies exactly what each cache holds changes the objective of *W* by at most 0.8%.
- **The forecast is usable.** On held-out traces it predicts 3.2% and 2.2% [1.7, 2.8] happen, so it errs on the cautious side.

![Calibration](../figures/fig6_calibration.png)

### 6.4 Where the baselines win

![Scenarios](../figures/fig4_scenarios.png)

- **Stateless** beats *W* in 7 of 20 scenarios at *K* = $0.50, and on every trace cell. In the scenario built to punish holding (17), *W*, *I* and *A* all cost 25% more.
- ***H*** has the lowest objective of all on the synthetic set at *K* = $0.50, 2.0% [1.3, 2.8] below *W*. From *K* = $1 on, *W* is better. *H* cannot go below about 23 forced compactions per 1,000 requests, and it is the slowest policy.
- **Upstream's policy without the risk term** (*V*) beats *W* on S-mono traces at *K* = $0.50 by 5.1% [3.1, 7.6].
- **Without the tool-loop lock** the traces have no forced compactions at all. Holding is then pure cost: widest-served pays 10%, 3% and 13% more than stateless.
- **The output reserve matters.** With 8K instead of 32K, *W* does beat stateless on S-mono traces, by 8%; with 64K, by 2%. On the vendor pools stateless stays ahead at every reserve.

### 6.5 The example session

![Timelines](../figures/fig3_timelines.png)

Window at the end of each phase of one 30-request session:

| Policy | 180K phase | 90K phase | 20K phase | 2K phase | Cost, USD | Forced |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Stateless | 256K | 128K | 128K | 32K | 0.29 | 1 |
| **A** widest-served | 256K | 256K | 256K | 256K | 0.54 | 0 |
| D cheapest next request | 256K | 128K | 128K | 32K | 0.29 | 0 |
| E hysteresis | 256K | 256K | 128K | 32K | 0.46 | 0 |
| F rolling window | 256K | 128K | 128K | 32K | 0.40 | 0 |
| G quantile | 256K | 128K | 128K | 32K | 0.29 | 0 |
| H value of computation | 256K | 256K | 128K | 32K | 0.37 | 0 |
| **W** utility + risk | 256K | 256K | 256K | 256K | 0.54 | 0 |
| **I** release | 256K | 256K | 256K | 256K | 0.54 | 0 |

*W* and *I* do not release here. They hold the 256K model down to 2K tokens, just like *A*. In the middle phases the risk of outgrowing 128K, priced at $0.50, outweighs the saving. In the last phase a loop would save one or two cents, less than the $0.05 friction of a move. The cheapest policies that step down pay about half. **On the session that motivated this work, the proposal does not help.**

### 6.6 Distance from the optimum

An exact offline optimum knows the whole session. In a setting where a compaction does not change the history, the stateless policy is within 6.1% (S-mono), 2.5% (Haiku and Sonnet) and 0.2% (OpenAI) of it on traces. Widest-served is 14.0%, 4.8% and 13.8% away. Perfect foresight could save little on these traces; a cleverer online policy can save less.

### 6.7 Worst cases

![Adversary](../figures/fig7_adversary.png)

An adversary that reacts to each choice pushes widest-served to 5.1 times the optimum, *W* to 2.1 and *I* to 1.5. The stateless policy stays within 1.3. Per session, *W* costs up to 9.7 times as much as widest-served on synthetic data, because it avoids compactions, and without them every later prompt stays long. In the worst case *A* pays $0.64 with 4 forced compactions and *W* pays $6.20 with none.

### 6.8 Corrected vendor pools

Checking the prices after the evaluation exposed two errors: GPT-5.4 mini takes at most 272K input tokens, and Sonnet 5.6 counts about 30% more tokens than Haiku 4.5. With both fixed, the picture is the same and slightly worse for holding:

| Pool | Policy | Cost, USD | Against stateless | Forced per 1,000 | Objective / stateless |
| --- | --- | ---: | ---: | ---: | ---: |
| Haiku 4.5 / Sonnet 5.6 | Stateless | 2,276 | – | 3.36 | – |
| Haiku 4.5 / Sonnet 5.6 | **A** widest-served | 2,529 | +11.1% | 2.87 | 1.099 [1.062, 1.141] |
| Haiku 4.5 / Sonnet 5.6 | **W** utility + risk | 2,281 | +0.2% | 3.36 | 1.002 [1.001, 1.004] |
| Haiku 4.5 / Sonnet 5.6 | **I** release | 2,284 | +0.4% | 3.34 | 1.003 [1.002, 1.005] |
| GPT-5.4 mini / GPT-5.4 | Stateless | 2,836 | – | 1.11 | – |
| GPT-5.4 mini / GPT-5.4 | **A** widest-served | 3,638 | +28.3% | 0.83 | 1.276 [1.080, 1.555] |
| GPT-5.4 mini / GPT-5.4 | **W** utility + risk | 2,849 | +0.5% | 1.09 | 1.004 [1.001, 1.010] |
| GPT-5.4 mini / GPT-5.4 | **I** release | 2,844 | +0.3% | 1.11 | 1.003 [1.001, 1.005] |

### 6.9 Overhead

Measured time of one decision in the policy code, without the router around it. The laptop was busy with other work (load average about 30), so these are upper bounds; each cell is the best of three runs.

| Policy | P50 / P95 / P99 µs, 4 candidates | P50 / P95 / P99 µs, 32 candidates | Bytes per session | Million decisions per second, 50,000 sessions, 1 → 8 workers |
| --- | ---: | ---: | ---: | ---: |
| Stateless | 0.2 / 0.4 / 0.5 | 0.7 / 1.5 / 1.6 | 0 | – |
| **A** widest-served | 0.3 / 0.7 / 0.8 | 1.2 / 2.6 / 2.9 | 24 | 1.1 → 3.8 |
| V utility | 0.4 / 0.7 / 0.8 | 1.3 / 2.8 / 3.4 | 208 | 0.7 → 1.9 |
| **W** utility + risk | 0.7 / 1.2 / 1.4 | 3.3 / 6.5 / 8.1 | 208 | 0.5 → 1.9 |
| H value of computation | 0.3 / 0.4 / 3.0 | 1.0 / 66.1 / 139.2 | 240 | 0.6 → 2.4 |
| **I** release | 0.8 / 1.1 / 1.3 | 3.1 / 5.7 / 7.2 | 448 | 0.5 → 2.3 |

Only *H*, which simulates futures, has a long tail. The bytes for *W* are the simulator's copy of state that upstream already keeps; with the fixed curve the new term adds none.

![Overhead](../figures/fig8_overhead.png)

## 7. What to do upstream

**Do not change a default on cost grounds.** On traces with vendor prices, at any *K* up to $1, no policy that holds a tier beats routing each request afresh. #9261 fixes a reported failure that this simulator does not reproduce: a client that plans for a 1M window and is then handed 131K. Its cost side can now be stated: +40%, +8% and +22% on the three trace pools.

**If anything is added, add one number to the session policy's trace.** The smallest useful step:

1. **Where.** `pkg/sessionpolicy`. `Decide` already compares candidates in USD per instruction, and `Terms` already explains each one. Not `pkg/selection`: it has no notion of a coming loop.
2. **What.** `Terms` gains `overflow`: the chance that the coming loop outgrows the step's window. `Step` gains the window, from `context_window_size`.
3. **State.** None. The growth curve ships in the existing `priors_file`, under its `calibration_id`.
4. **Observe first.** The value appears in the trace and does not enter the score. Comparing it with the `context_length_exceeded` refusals that follow shows whether it predicts anything in production.
5. **Then, separately,** a weight `overflow_usd`, default 0, set like `value_usd`: globally or per decision. Zero turns it off and reproduces today's scores exactly.
6. **Order.** Hard filters, locks, provider state and the user's own model choice act before the policy and stay untouched.

The strongest argument for the term is that order. The session policy runs *after* the tier hold of #9261 and overrides it, as that pull request documents. So where the policy is in apply mode, the last word on a session's window goes to a score that does not know about windows.

Two things need care. A record adds up its requests' prompt tokens, so a session's own growth per loop is not available today; section 6.3 suggests it is not needed. And [#9894](https://github.com/vllm-project/semantic-router/issues/9894) is assigned and changes the same function's token estimates.

This overlaps [#8533](https://github.com/vllm-project/semantic-router/issues/8533), so the main draft is a comment there and not a new issue. [upstream-drafts/](../upstream-drafts/) also has a feature request, should the maintainers prefer one, and a note on the open question of #9261. Nothing has been posted.

## 8. Related work

- **Online algorithms.** Ski rental [1] and its version with predictions [2, 3] give *I* its threshold. With several warm caches the problem becomes a metrical task system [4]; *I* does not solve that.
- **Cache-aware routing.** PARK [5] treats routing and cache retention for multi-turn serving together, from the provider's side. This study takes the caller's side, with list prices.
- **Multi-turn routing.** DialRouter [6], MTRouter [7], MultiTurnRoute [9] and MARS [10] choose models over a conversation for quality and cost. Switchcraft [8] routes tool calls. SWRouter [11] selects windows of conversation, not context tiers.
- **Practice.** LiteLLM's auto-router [12] escalates to a larger window at 95% of the current one.
- **Workloads.** Copilot traces [13] show the cache hit rate falling from 90% within a turn to 6% after a model switch, which is why a switch is expensive. [14, 15, 16] study cache residency, turn cost and agents that manage their own context.

Numbers refer to [references.md](../references/references.md).

## 9. Limitations

1. ***K* is assumed.** The conclusion flips within the range studied. Nobody has measured what a forced compaction costs an agent.
2. **Quality is assumed equal** across models. A real pool differs, and the session policy's quality term would then often dominate.
3. **One trace source.** One harness and one user population. Tool turns are inferred from pauses of at most 10 seconds; 5 and 30 seconds give the same ordering of stateless, *W* and *A*.
4. **Clients that adapt are not modelled.** Benefits of a stable window to such a client, the case #9141 reports, are missing, so the value of holding is understated.
5. **The refusal model is simplified.** A client always compacts to about 28K tokens and carries on.
6. **Prices are list prices on one day.**
7. **The freeze has no outside timestamp**, and descriptive statistics of the whole trace had been seen before it.
8. **"Unnecessary truncation" could not be compared.** The router refuses where a truncating one would cut, so it is near zero for every policy.
9. **V and W leave out** upstream's rule that a move down needs a new task or a request for speed, so they move down more readily than the router would.
10. **The oracle does not bound** scenario 13, whose policies see wrong token counts.
11. **Real tokenizers differ** between models; only section 6.8 corrects for it, and only for one pool.

## 10. Reproduce

[REPRODUCIBILITY.md](../REPRODUCIBILITY.md) has the commands. The full run takes about three minutes on a laptop and needs no network and no API key.
