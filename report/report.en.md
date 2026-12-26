# Cost-Aware Adaptive Context-Tier Routing for Long-Running LLM Agent Sessions

An offline study of pricing context overflow with recorded coding sessions, and a shadow-mode option for vLLM Semantic Router.

Samson Liu. Version 1.0.0, 26 December 2026.

Every cost in this report is simulated from list prices. None is a bill. No model was called, and no answer quality was measured.

## Abstract

A router that serves one agent session from several models can start a tool loop on a model whose context window the loop then outgrows. The request is refused and the client has to compact its history. Upstream's session policy prices tokens, caches, latency and switching, but not this risk. We add the missing term, the chance of overflow times its loss *K*, and ask whether it pays.

We use 757,431 recorded requests from 15,000 public agent sessions, split by repository and date, and 100,800 synthetic sessions. The plan, code and tuned parameters were hashed before any held-out run.

- **The loss is small.** From 902 recorded compactions we estimate that a compaction inside a loop costs $0.45 in tokens, which the bill already shows, and 86 seconds of waiting. At upstream's price of time that is $0.17, about a third of the $0.50 assumed in our first version.
- **The risk can be forecast.** A logistic forecast beats a plain growth curve on all five held-out sets.
- **The forecast does not pay.** At $0.17 and vendor list prices, no policy is measurably cheaper than stateless routing on recorded sessions. The main policy breaks even at $5.03 on Claude prices and $24.59 on GPT prices, 29 and 143 times the measured loss. On Claude prices it costs 13.6% more than stateless routing at $2, and 22.3% less at $10.
- **The complex policy is not better than the simple one**, and a corrected follow-up does not beat it either.

We therefore recommend recording the risk in shadow mode and leaving routing as it is. A tested option for the router does this and is off by default.

## 1. Introduction

Coding agents send their whole history with every request. A session's prompt grows from a few thousand tokens to hundreds of thousands, then drops when the client compacts it. A router that chooses among models with windows from 32K to 1M tokens has to decide, again and again, how much window a session needs. Wide models usually cost more per token.

Two mistakes are possible. The router can keep a session on a wide model long after its prompt became small. Or it can put the session on a narrow model that the next tool loop outgrows. The second mistake is visible: while a tool loop runs, the router keeps it on the model that started it, so a loop that outgrows its model is refused.

Version 0.1 of this study, on other traces [17], assumed that a refusal costs $0.50 and found that simple policies were hard to beat. This version replaces the assumption with a measurement, adds recorded sessions with clean splits, compares forecasts and policies under a frozen plan, and tests the result inside the real router. Its questions are:

1. What does a compaction cost, and how much of that is missing from the bill?
2. Can a router predict, when a loop starts, that the loop will outgrow a window?
3. Does acting on that prediction lower the total cost?
4. Can the router compute it without changing any behaviour?

The short answers are $0.17, yes, no at any loss we could measure, and yes.

**Contributions.** A cost estimate from recorded compactions that separates what was observed from what was inferred. Frozen splits of three public collections of agent sessions as numeric features. A comparison of twelve forecasts and nineteen policies, including two perfect-foresight bounds, plus an offline optimum. A break-even analysis that tells an operator how expensive a refusal must be before the term is worth using. An option for the router with tests against its real request handlers. We do not claim that the idea of pricing overflow is new. Our literature search was not systematic.

## 2. Related Work

**Routing over several turns.** Several systems choose a model per turn and account for the prompt cache or the horizon of a conversation [5–11]. Miao et al. [5] study routing together with cache retention. MTRouter [7] and MARS [10] learn from session history. LiteLLM's auto-router [12] moves a prompt to a larger model at 95% of a window and does not pin the session there, which is close to our stateless baseline. We keep the router's existing utility and add a single risk, so that its effect can be isolated.

**Length prediction.** The output length of a request is uncertain and heavy-tailed, and schedulers do better with a distribution than with one number [22, 24]. FLARE [27] and QUARTZ [28] route on predicted lengths or their quantiles, and R2-Router [23] chooses a length budget together with a model. We predict a different quantity: how far a whole tool loop will grow the prompt.

**Compaction.** Glass-Box [20] controls what a compaction keeps, Hinge [21] trains agents at compaction boundaries, and CARTA [25] plans compactions together with cache eviction inside a serving engine. CTXAgent [16] lets the agent manage its own context. We take the client's compaction as given and measure its cost from outside.

**Cost of agent work.** Weinberger and Hozez [19] find that removing tokens can raise the billed cost, because prompt caching dominates it. TurnCost [15] makes a related point about turns. HarnessTax [26] shows that the harness changes cost far more than success. In GitHub Copilot traces [13] the cache hit rate falls from 90% within a turn to 6% after a model switch, and cache residency in agent workloads has been studied at production scale [14]. Our simulator therefore prices cache reads and writes separately and uses each client's recorded behaviour.

**Online decisions.** Whether to hold a wide tier resembles renting or buying with uncertain predictions [1–4]. Version 0.1 proposed such a rule with a worst-case factor. It lost to simpler policies and is kept here as `x-release`.

## 3. Problem Formulation

A session is a sequence of requests. Request *t* has an estimated prompt of *s* tokens and an output limit of *r* tokens. Model *m* has a window *W(m)* and list prices for uncached input, cache writes, cache reads and output. A *tool loop* is an instruction together with the requests that carry its tool results. It stays on the model that started it.

A *refusal* happens when the model bound to a loop cannot hold the next request although another model could. The client then has its history summarised and continues from the summary.

At each new instruction the router picks the model with the lowest

```math
J(m,t) = C_{\mathrm{inference}} + C_{\mathrm{cache}} + \lambda\,P_{\mathrm{overflow}}(m)\,C_{\mathrm{overflow}}(m) + \beta\,C_{\mathrm{switch}} + \gamma\,C_{\mathrm{latency}}
```

among the models that pass every hard constraint. All terms are in USD, so λ and β are 1. γ is upstream's $0.002 per second. The hard constraints are the context window, required capabilities, state that only one provider can read, running tool loops, protection locks, data residency and safety rules, and explicit user choices. They are applied first, and no cost can buy a way around them.

**No double counting.** The simulator already charges the summary call and the rebuilt cache to the session. *C*<sub>overflow</sub>, written *K* below, therefore holds only what the bill does not show, such as waiting.

Policies are compared on the realised total

```math
J = \text{token cost} + K \times \text{refusals}
```

## 4. Existing Architecture

![Where the overflow risk enters the router](../figures/fig01_architecture.png)

*Figure 1. The request path. The new part is shaded.*

The study builds on `main` at `16d403f32146c5a4401e2b9c313f95bdcc34b228`. For each new instruction, the router matches a decision, drops the models that fail a hard constraint and, where a decision offers a ladder of models, lets the *session policy* rank the steps. Its utility has terms for expected quality, tokens, cache, latency, friction and hysteresis. The policy stays one instruction after a switch and needs a gain of at least $0.02 to move.

It has no term for a window. A request that is already too large is caught by the hard constraints. A request that fits now but starts a loop that will not fit is not noticed.

Pull request #9261 attacks the same failure in another way: it keeps a session on the widest window it has used. That is policy B below. [references/upstream.md](../references/upstream.md) records the state of the related issues and pull requests.

## 5. Proposed Method

### 5.1 Forecast

When a loop starts, a model has room for *W(m)* − *s* − *r* further tokens. The forecast is the chance that the loop grows by more.

- **Curve.** The share of training loops that grew past a given room, on 24 points from 512 tokens upwards.
- **Logistic.** Eight inputs: the curve, the share of this session's last eight loops that would have overflowed, their mean and last growth, how many there were, the prompt size and the tokens just added.

Both use only what the router knows when the loop starts, in 256 bytes per session.

### 5.2 Policies

| Policy | Rule |
| --- | --- |
| A stateless | cheapest model that fits, each time anew |
| B widest | never below the widest window that served the session (as in #9261) |
| C recent | as B, but forgets tiers not used recently |
| D minfit | narrowest model that fits |
| E cost | cheapest model with cache costs counted |
| F hysteresis, G rolling | leave a tier only after several smaller requests |
| H quantile | keep room for a quantile of past loop growth |
| I utility | upstream's session policy |
| **J one term** | I plus the curve's chance of overflow times *K* |
| K confident | J, but a move must pay at both ends of an interval |
| L selective | J with the logistic forecast, computed only where it can change the choice |
| **M whole loop** | prices every way the loop may go, a compaction inside it included |
| N optimum | knows the whole session; found by dynamic programming |
| J\*, M\* | J and M with perfect knowledge of the next loop |
| **O net loss** | the follow-up, Section 5.3 |

Three more policies from version 0.1 (`x-payback`, `x-resample`, `x-release`) are kept as rejected designs. All policies see the same limited view of a request. It has no field for the true size, the output or anything later.

M was the primary policy because it had the best mean score on the validation split. L spends effort on a forecast only where it can pay, an idea from the author's earlier Jev-BAH [18].

### 5.3 Follow-up: O-netloss

The held-out results showed that J and M overpay at medium losses. Both charge a refusal in full and ignore its benefit: after a compaction the history is short, and every later request is cheaper. O charges the net loss

```math
L(m) = \max\bigl(0,\; K - n\,\Delta(m)\bigr)
```

where Δ(*m*) is the price of a request just beyond *m*'s window less the price of one after a compaction, each on the cheapest model that holds it. *n* = 70 is the median number of requests that followed a compaction in the training data. It was not tuned. O was confirmed on a split that nothing had read before.

## 6. Mathematical Analysis

**Break-even of one decision.** Let a narrow model *a* and a wide model *b* have costs *u*<sub>a</sub> < *u*<sub>b</sub> without the overflow term, and overflow chances *p*<sub>a</sub> ≥ *p*<sub>b</sub>. With a switching margin δ, the added term moves a loop from *a* to *b* when

```math
K \ge \frac{u_b - u_a + \delta}{p_a - p_b}
```

Since *p*<sub>a</sub> − *p*<sub>b</sub> is at most 1, no forecast, however good, justifies a move when *K* is below *u*<sub>b</sub> − *u*<sub>a</sub> + δ. A better forecast cannot rescue a small loss.

**A region where O does nothing.** If *K* ≤ *n*Δ(*m*) for every model except the widest, the loss of each of them is zero. O then differs from upstream's utility only through the chance of outgrowing the widest model. With a 32K output reserve, *n*Δ is $1.69 for Haiku 4.5 and $10.39 for GPT-5.4 mini. As this predicts, O had exactly the cost and refusals of upstream's utility on every follow-up set, up to $1 on Claude prices and up to $10 on GPT prices. So at $0.17 O does nothing on these pools.

**Equal windows.** If all windows are equal, all chances are equal and the added term changes no ranking. With Haiku 4.5 replaced by Haiku 5.5, which has a 1M window, the largest difference between M and stateless routing on any recorded set is 0.0%.

**Skipping forecasts safely.** A wider window never has the higher chance of overflow. The least favourable case for model *a* against *b* is therefore equal chances if *W(a)* ≥ *W(b)*, and 1 against 0 otherwise. If *a* wins in that case against every other model, the forecast cannot change the choice and is skipped. Tests confirm that this changes no decision.

**No worst-case guarantee.** J, M and O have none. Section 14 reports what an adversary achieves.

**Work per decision.** For *k* models, J and L need O(*k*) forecasts and O needs O(*k*²) price lookups. M prices 14 possible loop sizes per model and needs up to O(14 *k*²). State is constant.

## 7. Experimental Setup

**Simulator.** A Go program replays each session request by request. It tracks which prefix each model has cached and for how long, applies the hard constraints, keeps loops on their model, and lets the client compact after a refusal as recorded clients do. It reproduces version 0.1's results exactly when given that version's settings.

**Prices.** Three pools carry the conclusions: Claude Haiku 4.5 with Sonnet 5.6, GPT-5.4 mini with GPT-5.4, and S-mono, four made-up tiers whose price rises with the window. Nine more are used for checks. The Claude pool charges Sonnet 1.3 times per token, since newer Claude models count about 30% more tokens for the same text. [references/pricing.md](../references/pricing.md) has every price and its source.

**Client compactions.** Recorded clients compacted at their own model's limit. Inside a tool loop, the simulator undoes this, because a router with other models would have met the longer prompt.

**Protocol.** Policies and forecasts were tuned on train and dev and compared on validation. Then the plan, the code and the parameters were hashed, and the held-out sets were run once. No third party has timestamped the hashes. The follow-up had its own plan, hashes and split.

**Statistics.** Repository groups are the unit of analysis: 30 on the test split. Intervals are 95% percentile bootstraps over groups with 10,000 resamples. Tests are two-sided sign-flip tests on paired group totals with 20,000 flips, with Holm's correction over the confirmatory family.

## 8. Dataset Description

*Table 1. What was kept and what was left out.*

| | SWE-chat | pi | AgentLogs |
| --- | ---: | ---: | ---: |
| Repositories | 186 | 10 | 4,815 |
| Sessions | 5,087 | 809 | 9,104 |
| Requests | 377,055 | 78,994 | 301,382 |
| User instructions | 35,275 | 5,295 | 9,104 |
| Input tokens, billions, cached ones included | 47.8 | 7.7 | 23.6 |
| Output tokens, millions, as recorded | 115.7 | 31.7 | 111.4 |
| Output tokens, millions, repaired | 196.6 | – | – |
| Compactions, automatic + manual | 991 + 75 | 413 | – |
| Context-overflow errors | 34 | 25 | – |
| Failed / all tool results | 16,899 / 422,466 | 4,454 / 82,701 | – |
| Left out: copied or duplicate requests | 5,723 | 1,994 | 0 |
| Left out: answers without usage | 3,382 | 901 | – |

A dash means that the source does not record the field.

SWE-chat [29] holds real sessions of open-source developers, mostly with Claude Code. The copy we used leaves out 707 of its 5,850 transcripts, in formats its viewer cannot show. pi is another agent, used with other models. AgentLogs holds cloud agents with one instruction per session. The licenses are ODC-BY, MIT or Apache-2.0, and CC-BY-4.0. This report contains information from [SWE-chat](https://huggingface.co/datasets/SALT-NLP/SWE-chat), which is made available under the [ODC Attribution License](https://opendatacommons.org/licenses/by/1-0/).

Only numbers were kept: times, token counts, prefix lengths and event marks. The repository contains no prompt, answer, tool output, path or name. Sessions and repositories carry sequence numbers instead of their identifiers. This is not full anonymity: whoever holds a public source can match its token counts to a row. Every SWE-chat and pi log was read twice with the same result, and no line failed to parse.

*Table 2. Splits of SWE-chat. Repositories that share an owner or a developer are in one group, and a group is in one split only.*

| Split | Groups | Sessions | Requests |
| --- | ---: | ---: | ---: |
| `train` | 38 | 1,459 | 106,708 |
| `dev` | 18 | 331 | 19,260 |
| `validation` | 23 | 343 | 33,895 |
| `test` | 30 | 750 | 83,911 |
| `test-early` | 36 | 783 | 45,917 |
| `test-later` | 37 | 984 | 58,663 |
| `unused` | 27 | 437 | 28,701 |

Train and dev end before 11 March 2026, and validation and test begin on that day. `test` shares neither repositories nor dates with training. `test-early` shares the period, and `test-later` shares repositories. `unused` was kept for the follow-up. pi and AgentLogs were never used for tuning forecasts or policies. The splits were drawn from counts and dates alone, before any policy ran.

The synthetic sessions cover 24 scenarios: growth, resets, bursts, bad estimates, missing prices, lost memory, provider failures, retrieval, reasoning and adversarial demand, among others.

![Demand of one session under two policies](../figures/fig02_demand_timeline.png)

*Figure 2. One recorded test session. Stateless routing stays on Haiku 4.5 and is refused twice. J moves to Sonnet 5.6, is never refused, and pays for a longer history.*

## 9. Evaluation Metrics

- **Token cost** in USD at list prices, with summaries, cache writes and cache reads.
- **Refusals** per 1,000 requests, for requests that another model could have held.
- ***J*** = cost + *K* × refusals, as a difference from stateless routing. Negative is better.
- **Break-even *K***: the loss at which a policy and stateless routing have the same *J*.
- **Regret** against an offline optimum that knows the whole session.
- **Forecasts**: Brier score and expected calibration error (ECE).
- **Hard-constraint violations**, model changes, time and memory per decision, throughput.

## 10. Main Results

### 10.1 What a compaction costs

*Table 3. Recorded compactions at the list price of the session's own model. Means; brackets are 95% intervals. "Net" subtracts what shorter prompts saved afterwards.*

| Compactions | n | Prompt before → after | Summary call | Cache rebuilt | Files read again | Gross | Net | Wait, s |
| --- | ---: | --- | ---: | ---: | ---: | --- | ---: | ---: |
| Claude Code, automatic | 528 | 163K → 50K | $0.19 | $0.23 | $0.035 | $0.46 [$0.42, $0.49] | −$3.68 | 95 |
| … of these inside a loop | 305 | 162K → 50K | $0.19 | $0.23 | $0.035 | $0.45 [$0.42, $0.50] | −$3.69 | 86 |
| Claude Code, manual | 36 | 153K → 53K | $0.43 | $0.27 | $0.025 | $0.73 [$0.39, $0.83] | −$2.63 | – |
| pi with Claude models | 97 | 108K → 39K | $0.32 | $0.18 | $0.026 | $0.53 [$0.49, $0.80] | −$3.05 | – |

**Observed directly:** prompt sizes before and after, the time until the next request, and what later requests read from the cache. **Inferred:** the summary call, which the logs do not show. We price it as a read of the history, cached if the cache should still be warm, plus a summary of the recorded length.

- An automatic compaction costs $0.46 in tokens and saves $0.056 on each later request. Half are repaid within 8 requests, and half are followed by at least 68. In tokens, a compaction usually *saves* money.
- What the bill does not show is the wait. Inside a loop it is 86 s [77, 111], which at $0.002 per second is **$0.17** [$0.15, $0.22]. The median is 84 s. We left out 4 of 305 waits: those above ten minutes, when nobody may have been waiting, and those with a clock error. With the long ones the mean is 103 s, or $0.21.
- The share of failed tool calls did not change measurably: 4.7% before, 5.3% after, difference [−0.3%, +1.8%]. Files read a second time rose from 13.9% to 24.2%. Their tokens are in the table.

**These are not causal estimates.** Claude Code compacts ahead of its limit by its own rule, so most of these events were not overflows. A few real overflow errors exist: in pi's logs, 25 requests were refused, and the client compacted and went on in 23 cases. We use the recorded compactions to describe what a client does after a refusal. We do not claim that a routing decision would have caused exactly this cost.

**Compared with version 0.1.** That version assumed $0.50 and swept *K* from $0 to $100. The measured $0.17 is at the low end. It depends on the price of time: at $60 per hour instead of upstream's $7.20, the same wait is worth $1.44. Lost work, broken plans and user annoyance are not measured and may matter more.

### 10.2 Forecasts

*Table 4. Forecasts at the start of a loop, over all windows it could be served on. Lower Brier scores and ECE are better.*

| Set | Forecasts | Overflow rate | Brier, curve | Brier, logistic | Difference and 95% interval | Brier, boosted trees | ECE, curve | ECE, logistic |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| `test` | 22,763 | 5.9% | 0.0375 | 0.0347 | −0.0028 [−0.0052, −0.0009] | 0.0348 | 0.0129 | 0.0118 |
| `test-early` | 19,428 | 5.0% | 0.0300 | 0.0277 | −0.0023 [−0.0036, −0.0008] | 0.0276 | 0.0077 | 0.0029 |
| `test-later` | 27,760 | 4.1% | 0.0287 | 0.0264 | −0.0023 [−0.0039, −0.0009] | 0.0266 | 0.0054 | 0.0023 |
| `pi` | 26,580 | 5.8% | 0.0436 | 0.0398 | −0.0037 [−0.0072, −0.0023] | 0.0399 | 0.0194 | 0.0192 |
| `agentlogs` | 48,141 | 11.8% | 0.0703 | 0.0523 | −0.0180 [−0.0192, −0.0167] | 0.0532 | 0.0710 | 0.0291 |

The logistic forecast beats the curve on all five sets. Boosted trees are no better than the logistic model. Both forecasts understate the largest risks (Figure 3), most of all on AgentLogs, whose single long loops look unlike the training data.

![Calibration on five held-out sets](../figures/fig04_calibration.png)

*Figure 3. Calibration. Each point is a tenth of the forecasts.*

### 10.3 Routing

*Table 5. Difference in J from stateless routing on the test split. The last column is the Holm-corrected p-value of M.*

| Pool | *K* | B widest | I utility | J one term | M whole loop, 95% interval | p |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Haiku 4.5 / Sonnet 5.6 | $0.17 | +4.9% | 0.0% | 0.0% | **0.0%** [0.0%, 0.0%] | 1 |
| Haiku 4.5 / Sonnet 5.6 | $0.50 | +4.1% | 0.0% | 0.0% | **0.0%** [0.0%, +0.2%] | 1 |
| Haiku 4.5 / Sonnet 5.6 | $2 | +1.2% | 0.0% | +14.7% | **+13.6%** [+3.0%, +24.8%] | 1 |
| Haiku 4.5 / Sonnet 5.6 | $10 | −5.3% | 0.0% | −22.3% | **−22.3%** [−31.5%, −15.8%] | 0.0062 |
| GPT-5.4 mini / GPT-5.4 | $0.17 | +2.6% | 0.0% | 0.0% | **0.0%** [0.0%, 0.0%] | 1 |
| GPT-5.4 mini / GPT-5.4 | $0.50 | +2.4% | 0.0% | 0.0% | **0.0%** [0.0%, 0.0%] | 1 |
| GPT-5.4 mini / GPT-5.4 | $2 | +1.8% | 0.0% | +11.9% | **+5.8%** [0.0%, +22.0%] | 1 |
| GPT-5.4 mini / GPT-5.4 | $10 | −0.3% | 0.0% | +28.6% | **+30.6%** [+3.9%, +66.3%] | 1 |
| S-mono | $0.17 | +8.4% | +2.2% | +2.3% | **+2.8%** [+1.2%, +7.8%] | 0.0039 |
| S-mono | $0.50 | +4.9% | +1.4% | +4.5% | **+4.9%** [+1.5%, +10.4%] | 1 |
| S-mono | $2 | −2.4% | −0.4% | −22.2% | **−24.5%** [−37.1%, −14.7%] | 0.0015 |
| S-mono | $10 | −9.0% | −2.0% | −65.8% | **−66.7%** [−76.2%, −59.5%] | 0.0015 |

- **At the measured loss nothing is measurably better than stateless routing at list prices.** This holds for every policy, list-price pool and recorded set. On both main list-price pools M makes practically the same choices, and on S-mono it costs 2.8% more. Over all 448 combinations, made-up prices included, the largest gain is 1.0%, for B on AgentLogs with S-mono.
- **At $2 the Claude and the made-up pool disagree.** M costs 13.6% more than stateless routing on Claude prices and 24.5% less on S-mono. Only the second survives correction.
- **At $10 M helps on two pools** (−22.3% and −66.7%) and costs more on the third (+30.6%), although that is not significant after correction.
- **Against upstream's utility the picture is the same.** Up to $0.50 on the two main list-price pools, M differs from it by at most 0.04%. After correction M is better at $10 on Claude prices (−22.3%) and at $2 and $10 on S-mono (−24.2% and −66.1%). No other difference is significant.

No policy broke a hard constraint in any run.

![Policies at three losses](../figures/fig05_policies.png)

*Figure 4. All policies on the test split at Claude prices.*

*Table 6. Loss at which each policy breaks even with stateless routing.*

| Pool | B widest | H quantile | J one term | M whole loop | M over measured loss | Hourly value of waiting at M's break-even |
| --- | --- | --- | --- | --- | ---: | ---: |
| Haiku 4.5 / Sonnet 5.6 | $2.87 [$1.47, $6.61] | $4.77 [$2.91, $6.16] | $5.11 [$2.79, $6.41] | $5.03 [$2.69, $6.35] | 29× | $210 |
| GPT-5.4 mini / GPT-5.4 | $8.38 [$5.82, $23.20] | $22.84 [$10.84, $43.94] | $24.01 [$9.91, $40.91] | $24.59 [$12.23, $42.18] | 143× | $1,026 |
| S-mono | $1.30 [$1.05, $1.83] | $2.04 [$1.18, $2.71] | $0.72 [$0.56, $0.91] | $0.88 [$0.59, $1.19] | 5× | $37 |

Waiting would have to be worth $210 an hour before M paid on Claude prices, and $1,026 on GPT prices. On S-mono $37 is enough, which is within the range of a developer's wage. Whether the term pays therefore depends on the price list more than on the forecast.

![Break-even](../figures/fig07_breakeven.png)

*Figure 5. J against stateless routing as the loss grows from $0.01 to $100. Bands are 95% intervals.*

![Cost against refusals](../figures/fig03_pareto.png)

*Figure 6. Every refusal avoided is paid for in tokens. J\* knows the next loop.*

### 10.4 Is the complex policy worth it?

*Table 7. M against J on the test split.*

| Pool | *K* | Difference and 95% interval | p | p, corrected |
| --- | ---: | --- | ---: | ---: |
| Haiku 4.5 / Sonnet 5.6 | $2 | −0.9% [−1.9%, 0.0%] | 0.104 | 1 |
| Haiku 4.5 / Sonnet 5.6 | $10 | 0.0% [−0.9%, +1.3%] | 0.980 | 1 |
| GPT-5.4 mini / GPT-5.4 | $2 | −5.5% [−15.5%, −0.1%] | 0.065 | 1 |
| GPT-5.4 mini / GPT-5.4 | $10 | +1.6% [−4.5%, +8.7%] | 0.620 | 1 |
| S-mono | $2 | −2.9% [−5.6%, −0.2%] | 0.082 | 1 |
| S-mono | $10 | −2.7% [−5.6%, +0.3%] | 0.171 | 1 |

No. M prices the whole loop and needs a 14-way expectation per model. None of its advantages over the one-term policy J survives correction. By the rule fixed in the plan, the simple form is the one to propose.

### 10.5 Follow-up

*Table 8. O-netloss against stateless routing. Only `unused` confirms; the other rows were seen before O was designed.*

| Set | Pool | *K* = $0.17 | $2 | $5 | $10 |
| --- | --- | --- | --- | --- | --- |
| `unused` | Haiku 4.5 / Sonnet 5.6 | +0.1% [0.0%, +0.3%] | +0.1% [0.0%, +0.2%] | −16.2% [−20.3%, −10.1%] | −30.4% [−39.0%, −18.9%] |
| `unused` | GPT-5.4 mini / GPT-5.4 | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] |
| `unused` | S-mono | +1.0% [+0.2%, +2.3%] | −52.0% [−59.1%, −44.6%] | −76.0% [−78.9%, −72.6%] | −84.9% [−86.8%, −82.9%] |
| `test` | Haiku 4.5 / Sonnet 5.6 | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | +0.1% [−8.8%, +7.9%] | −20.8% [−32.3%, −13.7%] |
| `test` | GPT-5.4 mini / GPT-5.4 | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] |
| `test` | S-mono | +2.2% [+0.7%, +6.9%] | −30.2% [−40.7%, −24.2%] | −54.0% [−64.5%, −46.5%] | −66.0% [−76.1%, −58.1%] |
| `pi` | Haiku 4.5 / Sonnet 5.6 | +0.5% [0.0%, +1.2%] | −0.1% [−0.3%, 0.0%] | −10.6% [−12.7%, −2.8%] | −26.8% [−31.6%, −6.7%] |
| `pi` | GPT-5.4 mini / GPT-5.4 | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] |
| `pi` | S-mono | +4.3% [+1.3%, +5.7%] | −48.4% [−59.9%, −41.4%] | −72.6% [−77.9%, −69.3%] | −82.3% [−85.8%, −80.9%] |
| `agentlogs` | Haiku 4.5 / Sonnet 5.6 | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | +5.4% [−0.4%, +10.4%] | −2.1% [−11.2%, +7.6%] |
| `agentlogs` | GPT-5.4 mini / GPT-5.4 | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] |
| `agentlogs` | S-mono | 0.0% [0.0%, +0.1%] | −55.5% [−57.4%, −53.6%] | −78.0% [−79.2%, −76.7%] | −87.3% [−88.2%, −86.2%] |

The plan had three tests on the unused split. **O failed the first.** It was expected to beat J at $2 on Claude prices and at $10 on GPT prices, and was +2.2% [+0.7%, +3.5%] and 0.0% against it. It passed the other two. At three settings where J gains, no interval of O against J reaches 5%; the highest ends at +3.1%. On the two main list-price pools O cost at most 0.09% more than stateless routing, where the plan allowed 2%. At $10 on Claude prices it reached −30.4% [−39.0%, −18.9%]. Its weakest result elsewhere is +5.4% on AgentLogs at $5, with an interval that includes zero. On S-mono it is not harmless: at $0.17 it costs more than stateless routing on five of the six recorded sets, by up to 4.3%, with intervals above zero. We use O in the router because it stays inactive at small losses on list prices, not because it is best.

### 10.6 Transfer

*Table 9. M against stateless routing on the other recorded sets.*

| Set | Pool | *K* = $0.17 | $2 | $10 |
| --- | --- | --- | --- | --- |
| `test-early` | Haiku 4.5 / Sonnet 5.6 | 0.0% [0.0%, 0.0%] | +0.5% [−0.7%, +1.6%] | −17.9% [−27.6%, −9.5%] |
| `test-early` | GPT-5.4 mini / GPT-5.4 | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | +0.5% [0.0%, +1.0%] |
| `test-early` | S-mono | +2.0% [+0.9%, +3.2%] | −53.1% [−57.4%, −45.2%] | −84.6% [−85.5%, −82.6%] |
| `test-later` | Haiku 4.5 / Sonnet 5.6 | +0.2% [0.0%, +0.3%] | +0.7% [−1.0%, +3.5%] | −32.3% [−39.0%, −24.2%] |
| `test-later` | GPT-5.4 mini / GPT-5.4 | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | +4.1% [−4.0%, +20.2%] |
| `test-later` | S-mono | +4.6% [+1.7%, +8.3%] | −43.6% [−47.3%, −35.2%] | −79.2% [−82.6%, −74.8%] |
| `pi` | Haiku 4.5 / Sonnet 5.6 | +0.5% [0.0%, +1.2%] | −1.0% [−4.2%, −0.1%] | −35.1% [−39.5%, −15.0%] |
| `pi` | GPT-5.4 mini / GPT-5.4 | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | +1.5% [0.0%, +2.0%] |
| `pi` | S-mono | +8.9% [+1.8%, +12.1%] | −51.9% [−61.5%, −46.5%] | −82.8% [−85.9%, −81.4%] |
| `agentlogs` | Haiku 4.5 / Sonnet 5.6 | 0.0% [0.0%, 0.0%] | +19.8% [+14.6%, +25.7%] | −6.1% [−15.9%, +4.8%] |
| `agentlogs` | GPT-5.4 mini / GPT-5.4 | 0.0% [0.0%, 0.0%] | 0.0% [0.0%, 0.0%] | +1.3% [+0.6%, +2.1%] |
| `agentlogs` | S-mono | 0.0% [0.0%, +0.1%] | −55.6% [−57.5%, −53.7%] | −85.2% [−86.2%, −84.1%] |

The pattern repeats: nothing at the measured loss, mixed results in between, gains at $10 on Claude prices and S-mono. At $2 the largest extra cost is on AgentLogs.

*Table 10. All synthetic scenarios together, at S-mono prices. `synthetic-transfer` uses the forecast fitted on real sessions.*

| Sessions | *K* | B widest | J one term | M whole loop |
| --- | ---: | --- | --- | --- |
| `synthetic` | $0.17 | +74.8% [+73.3%, +76.4%] | +1.3% [+1.2%, +1.4%] | +1.1% [+1.0%, +1.2%] |
| `synthetic` | $0.50 | +27.7% [+26.8%, +28.6%] | −8.4% [−8.6%, −8.3%] | −8.3% [−8.5%, −8.2%] |
| `synthetic` | $2 | −21.9% [−22.1%, −21.7%] | −46.4% [−46.6%, −46.2%] | −49.6% [−49.7%, −49.5%] |
| `synthetic` | $10 | −44.3% [−44.5%, −44.2%] | −81.7% [−81.8%, −81.6%] | −80.8% [−80.9%, −80.7%] |
| `synthetic-transfer` | $0.17 | +76.3% [+72.7%, +79.9%] | +0.9% [+0.7%, +1.2%] | −1.3% [−1.5%, −1.0%] |
| `synthetic-transfer` | $0.50 | +28.6% [+26.6%, +30.7%] | −8.4% [−8.6%, −8.2%] | −8.7% [−8.9%, −8.4%] |
| `synthetic-transfer` | $2 | −21.6% [−22.1%, −21.0%] | −43.0% [−43.5%, −42.5%] | −46.5% [−46.8%, −46.2%] |
| `synthetic-transfer` | $10 | −44.4% [−44.8%, −44.0%] | −78.3% [−78.6%, −78.1%] | −79.6% [−79.8%, −79.4%] |

The synthetic sessions favour the risk term from $0.50 upwards. They contain far more overflows than the recorded sessions do, and we give them less weight for that reason.

### 10.7 In the router

The option `overflow_risk` implements O with the curve forecast, in the modes disabled, shadow and apply. Tests drive the real request handlers with mock backends.

- **No change unless asked.** In 24 of 24 combinations of adapter, API, streaming and backend format, the modes disabled, shadow, and apply under an observing policy gave the same status, headers, body, backend calls and stored memory as a router without the option.
- **Apply works.** A long instruction moves to the wide model and its loop completes. On the narrow model it ends in a 400.
- **Isolation.** 24 concurrent sessions keep their own state, without a data race.
- **Same numbers.** 60 reference decisions from the simulator match.
- **What this does not show.** These tests validate shadow mode in the router's code. They are not a production deployment. They say nothing about how well the forecast fits real traffic, what the option costs under load, or whether apply mode is safe for users. The option has not been deployed anywhere.

*Table 11. The router's complete `pkg/extproc` test suite.*

| Tree | Tests | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: | ---: |
| `main` | 2,911 | 2,906 | 2 | 3 |
| `main` + #9261 | 2,947 | 2,942 | 2 | 3 |
| `main` + this option | 2,916 | 2,911 | 2 | 3 |
| `main` + #9261 + this option | 2,952 | 2,946 | 3 | 3 |

Two tests fail on unmodified `main` on our machine too: one lacks a TLS root, one compares compressed bytes that differ under Go 1.27. The additional failure in the last row is a fault in #9261 itself, which removes every model from some workflows and Fusion quorums. It occurs with the option on or off and disappears with a fix developed separately. [integration/README.md](../integration/README.md) has the details.

## 11. Ablation Studies

*Table 12. Change in J when one part of M is changed. An asterisk marks a 95% interval that excludes zero, without correction.*

| Variant of M | Claude $2 | Claude $10 | GPT $2 | GPT $10 | S-mono $2 | S-mono $10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No overflow term | −12.0%* | +28.7%* | −5.5% | −23.5%* | +31.9%* | +194.7%* |
| One added term, curve (this is J) | +0.9%* | 0.0% | +5.8%* | −1.6% | +2.9%* | +2.8% |
| One added term, logistic | +0.1% | −2.5% | +5.5%* | −2.2% | +2.5% | −1.2% |
| Whole loop, curve forecast only | −0.7% | +1.7% | −5.5% | −4.6%* | +6.1%* | +2.7% |
| Forecast without the session's past | −1.3%* | +1.3% | 0.0% | −5.3%* | +0.6%* | +1.1% |
| Interval instead of a point forecast | −1.4%* | +0.5% | 0.0% | −3.4%* | −0.3% | −0.5% |
| Counting 10 requests after the loop | −1.5%* | 0.0%* | −5.5% | −2.6% | −2.5%* | −0.6%* |
| Counting 40 requests after the loop | −7.1%* | +0.9% | −5.5% | −15.2%* | −7.7%* | −1.1% |
| Switching margin $0.10 | −1.0%* | +0.8% | 0.0% | −2.9%* | −0.3% | −0.6%* |
| Never skipping the forecast | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

- **The overflow term decides everything.** Without it M is better at $2 on Claude prices and far worse at $10.
- **The better forecast buys little.** Replacing it with the curve, or removing the session's past, helps in some cells and hurts in others.
- **What M leaves out matters more.** Counting the cheaper requests after a compaction lowers J in every pool at $2. This led to O.
- **Skipping forecasts is free.** It saves 7% to 35% of them and changes nothing.

## 12. Sensitivity Analysis

*Table 13. M against stateless routing when one assumption changes.*

| Assumption | Claude $0.50 | Claude $10 | GPT $0.50 | GPT $10 | S-mono $0.50 | S-mono $10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No output reserve | 0.0% | −19.9% | +0.5% | +14.8% | −0.9% | −70.5% |
| 8K reserve | +0.3% | −17.6% | +0.2% | +22.6% | +2.1% | −62.0% |
| 64K reserve | +0.1% | −36.9% | 0.0% | +26.4% | −25.6% | −86.9% |
| 128K reserve | +2.7% | −82.2% | 0.0% | +8.2% | +0.9% | −32.4% |
| Loops may change model | 0.0% | 0.0% | 0.0% | 0.0% | +0.1% | +0.1% |
| Client compactions as recorded | 0.0% | −21.2% | 0.0% | +30.7% | +4.8% | −67.0% |
| Refused requests lose no history | 0.0% | −18.7% | 0.0% | −5.7% | −0.5% | −50.2% |
| Exact knowledge of the caches | 0.0% | −22.3% | 0.0% | +30.1% | +4.9% | −66.7% |
| Version 0.1's client | 0.0% | −17.2% | 0.0% | +33.9% | +8.8% | −58.0% |

On the two main list-price pools M never beats stateless routing at $0.50, whatever the assumption. S-mono is less stable: with a 64K reserve, M gains there already at $0.50. On the list-price pools a larger reserve also makes refusals more common.

![Model changes](../figures/fig06_transitions.png)

*Figure 7. Pricing refusals adds moves between models. On Claude prices, very large losses make both policies settle on the wide model, and the moves stop.*

## 13. Scalability Analysis

*Table 14. Time per decision in microseconds, on a laptop with other work running.*

| Policy | P50 | P95 | P99 | P99.9 | P50 with 32 models | Allocations | Bytes per session |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A-stateless | 0.18 | 0.21 | 0.29 | 0.48 | 0.60 | 0 | 0 |
| H-quantile | 0.72 | 0.83 | 1.01 | 1.41 | 1.25 | 0 | 256 |
| I-utility | 0.29 | 0.38 | 0.49 | 0.79 | 1.18 | 0 | 256 |
| J-utility+risk | 0.48 | 0.65 | 0.81 | 1.12 | 2.51 | 0 | 256 |
| O-netloss | 0.60 | 0.90 | 1.05 | 1.35 | 10.03 | 0 | 256 |
| K-confident | 0.93 | 1.33 | 1.54 | 2.03 | 6.08 | 0 | 256 |
| L-selective | 1.81 | 2.60 | 2.82 | 3.51 | 13.52 | 0 | 256 |
| M-hybrid | 9.67 | 11.39 | 12.23 | 26.16 | 68.76 | 0 | 256 |

*Table 15. Decisions per second against a locked, sharded session store.*

| Policy | Sessions | 1 worker | 2 | 4 | 8 | Speed-up |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| J-utility+risk | 1,000 | 1,225K | 2,432K | 4,210K | 5,941K | 4.9× |
| J-utility+risk | 50,000 | 304K | 216K | 1,383K | 2,670K | 8.8× |
| O-netloss | 1,000 | 992K | 1,919K | 3,143K | 4,277K | 4.3× |
| O-netloss | 50,000 | 449K | 842K | 1,532K | 2,130K | 4.7× |
| M-hybrid | 1,000 | 120K | 154K | 520K | 742K | 6.2× |
| M-hybrid | 50,000 | 35K | 76K | 281K | 486K | 13.9× |

*Table 16. The router's session policy per instruction.*

| Mode | Median, µs | Bytes | Allocations |
| --- | ---: | ---: | ---: |
| `disabled` | 6.2 | 3016 | 15 |
| `shadow` | 9.5 | 4528 | 25 |
| `apply` | 9.6 | 4528 | 25 |

![Decision time](../figures/fig08_latency.png)

*Figure 8. Decision time offline and in the router.*

![Memory](../figures/fig09_memory.png)

*Figure 9. Policy state grows with the number of sessions, not with their length.*

Each throughput cell is one run on a busy laptop, so a speed-up above the number of workers is noise. The costs are negligible next to a model call that takes seconds. At the median M takes 20 times as long as J, another reason to prefer J's form.

## 14. Failure Cases

- **Workloads where M loses.** On 6 of 24 synthetic scenarios M is worse than stateless routing at $0.50 with an interval above zero. The worst are retrieval (+60.2%), adversarial demand (+25.7%) and expensive wide models (+16.5%).
- **Medium losses at list prices.** At $2 on Claude prices, M avoids refusals (4.56 → 2.87 per 1,000 requests) but pays more for them than they cost ($2,589 → $3,330).
- **Knowing more can be worse.** J\*, which knows the next loop exactly, is still worse than stateless routing at $2 on Claude prices. It avoids each refusal and ignores that a compaction makes later requests cheaper.
- **Distance from the optimum.** At $10 on Claude prices, regret is 39.5% for stateless routing, 15.1% for J and 16.8% for M. At $0.50 stateless routing is within 5.4%.

![Synthetic scenarios](../figures/fig10_failures.png)

*Figure 10. M on each synthetic scenario at $0.50.*

*Table 17. Largest cost against the offline optimum that an adversary found, at K = $0.50.*

| Policy | Claude | GPT | S-mono | Two made-up tiers |
| --- | ---: | ---: | ---: | ---: |
| A-stateless | 1.17 | 1.05 | 1.17 | 1.22 |
| B-widest | 1.36 | 2.51 | 2.11 | 4.00 |
| H-quantile | 1.17 | 1.05 | 1.17 | 1.22 |
| I-utility | 1.36 | 2.51 | 2.11 | 4.00 |
| J-utility+risk | 1.36 | 2.51 | 2.11 | 4.00 |
| M-hybrid | 1.36 | 1.09 | 2.11 | 1.23 |
| O-netloss | 1.36 | 2.51 | 2.11 | 4.00 |

The adversary raises demand as soon as a policy steps down, or tries random phase lengths. Stateless routing is the most robust. These are the worst cases found, not bounds.

**A bug found late.** Fuzzing for this report showed that M returned no model when it was offered one that the prompt already exceeded. The simulator never offers such a model. After the fix, a full rerun reproduced 29 of 29 result files, with equal counts and amounts equal to the ninth digit.

## 15. Threats to Validity

**Construct.** *K* prices waiting only, at a rate taken from upstream's code. Quality is assumed equal across models. If a wide model also answers better, or a compaction harms the work, the balance changes.

**Internal.** The recorded sessions were produced under their own clients' limits. Undoing compactions inside loops is a reconstruction. Prompt growth after a different routing decision may differ from what was recorded. Output tokens in Claude Code logs are often too low and were repaired from prompt growth.

**External.** The data covers public coding sessions, mostly from one client. Company workloads, other tasks and longer contexts may behave differently. AgentLogs shows that a forecast can be off when loops look different. Prices change, and Section 10 shows how much depends on them.

**Statistical.** The test split has 30 repository groups, and a few large ones carry much of the cost. Wide intervals are the result. The absence of a significant difference is not proof of equality.

**Researcher.** One author designed, ran and wrote the study, with help from an AI assistant. The plan was frozen but not registered with a third party.

## 16. Limitations

- No model was called. No claim is made about answer quality or task success.
- The $0.17 rests on compactions that were mostly not overflows, on one price of time, and on waiting alone.
- No production traffic. The router tests use mock backends on one machine.
- Times were measured on one laptop with other work running. They show an order of magnitude and a ranking, not more.
- The router option uses the curve, not the better logistic forecast, and does not know about a configured mid-loop handoff (#10110).
- The cost of a refusal to a user's work is unknown. An operator who knows it can use Table 6.
- The literature search was not systematic.

## 17. Future Work

1. Collect shadow records from a real deployment and compare forecast and outcome.
2. Measure what a compaction does to task success. Upstream's #5540 asks this question. The answer decides whether a larger *K* is justified.
3. Use the session's own token records, which #9894 is adding, as forecast inputs.
4. Warn a client before its loop overflows, so that it can compact at a good moment. This may be worth more than moving the loop.

## 18. Conclusion

The risk that a tool loop outgrows its model can be forecast cheaply and well. Acting on it does not pay at the loss we could measure, because a compaction mostly pays for itself and the wait is short. It would pay if a refusal cost $5.03 or more on Claude prices, or $24.59 on GPT prices. We found no evidence that it does.

The result is a small option for the router that records the risk and changes nothing by default, and a table that tells operators when to reconsider.

## References

1. A. R. Karlin, M. S. Manasse, L. Rudolph, D. D. Sleator. Competitive snoopy caching. *Algorithmica* 3, 79–119, 1988. [doi:10.1007/BF01762111](https://doi.org/10.1007/BF01762111)
2. M. Purohit, Z. Svitkina, R. Kumar. Improving Online Algorithms via ML Predictions. *NeurIPS* 2018. [abstract](https://proceedings.neurips.cc/paper_files/paper/2018/hash/73a427badebe0e32caa2e1fc7530b7f3-Abstract.html)
3. A. Wei, F. Zhang. Optimal Robustness-Consistency Trade-offs for Learning-Augmented Online Algorithms. [arXiv:2010.11443](https://arxiv.org/abs/2010.11443), 2020.
4. A. Antoniadis, C. Coester, M. Elias, A. Polak, B. Simon. Online metric algorithms with untrusted predictions. [arXiv:2003.02144](https://arxiv.org/abs/2003.02144), 2020.
5. S. Miao, T. Nie, Y. Zhou, S. Yuan, Y. Lu, Y. Zhu. Routing and Cache Retention for Multi-Turn LLM Inference: Theory and Implementation. [arXiv:2611.34584](https://arxiv.org/abs/2611.34584), 2026.
6. J. Zhang et al. From Myopic Selection to Long-Horizon Awareness: Sequential LLM Routing for Multi-Turn Dialogue. [arXiv:2604.12385](https://arxiv.org/abs/2604.12385), 2026.
7. Y. Zhang et al. MTRouter: Cost-Aware Multi-Turn LLM Routing with History-Model Joint Embeddings. [arXiv:2604.23530](https://arxiv.org/abs/2604.23530), 2026.
8. S. Agarwal et al. Switchcraft: AI Model Router for Agentic Tool Calling. [arXiv:2605.07112](https://arxiv.org/abs/2605.07112), 2026.
9. J. Xue, M. Zheng, H. Huang, Q. Lou. MultiTurnRoute: A Platform for Building and Evaluating Multi-Turn LLM Routers. [arXiv:2611.10848](https://arxiv.org/abs/2611.10848), 2026.
10. M. Wang, J. Zuo, Z. Dai, Z. Wang, F. Kong. MARS: Memory-Aware Routing for Session-Level LLM Assistants. [arXiv:2610.23583](https://arxiv.org/abs/2610.23583), 2026.
11. Y. Wang et al. SWRouter: Similarity-Contractive Window Routing for Multi-Turn Large Language Model Conversations. [arXiv:2609.11414](https://arxiv.org/abs/2609.11414), 2026.
12. LiteLLM. Auto-Router: Route on Context Size and Modality. 2026. <https://docs.litellm.ai/blog/auto-router-more-routing-configurations>
13. B. Liu et al. Agentic Coding in the Wild: Characterizing GitHub Copilot Traces at Production Scale. [arXiv:2608.00101](https://arxiv.org/abs/2608.00101), 2026.
14. M. Arya et al. Understanding KV Residency in Production-Scale Agentic LLM Workloads. [arXiv:2610.22863](https://arxiv.org/abs/2610.22863), 2026.
15. P. Kumar, R. K. Pandey. TurnCost: Turns, Not Observations: Cache-Aware Loop Engineering for Coding Agents. [arXiv:2610.15093](https://arxiv.org/abs/2610.15093), 2026.
16. M. Busch, M. Tacke, R. C. Aydin, C. Feiler, C. J. Cyron. CTXAgent: Self-Controlled Context Management of LLM Agents. [arXiv:2610.34425](https://arxiv.org/abs/2610.34425), 2026.
17. SemiAnalysis. `cc-traces-weka-with-subagents-060526`, revision `8a5df339ba3c31a48dd79a2f5ceb81e08679266b`, Apache-2.0. <https://huggingface.co/datasets/semianalysisai/cc-traces-weka-with-subagents-060526>. Used by v0.1 only.
18. S. Liu. Jev-BAH: Budget-Aware Hybrid Retrieval for Cost-Efficient Agent Skill Selection. Version 1.0.0rc5, 2026. <https://github.com/samsonliu11/Jev-BAH>
19. S. Weinberger, A. Hozez. Token Reduction Is Not Cost Reduction. [arXiv:2607.12161](https://arxiv.org/abs/2607.12161), 2026.
20. B. Cao et al. Glass-Box Your Compaction: Explaining and Controlling Agent Working Memory with Graph Edits. [arXiv:2612.37982](https://arxiv.org/abs/2612.37982), 2026.
21. C. Sun et al. Hinge: Learning Efficient Long-Horizon Software Agents from Compaction Boundaries. [arXiv:2612.23859](https://arxiv.org/abs/2612.23859), 2026.
22. J. Wang, Y.-Y. Qian, K. Xue, C. Qian, P. Zhao, Z.-H. Zhou. Robust Length Prediction: A Perspective from Heavy-Tailed Prompt-Conditioned Distributions. [arXiv:2604.07931](https://arxiv.org/abs/2604.07931), 2026.
23. J. Xue, Q. Lou, J. Xing, H. Huang. R2-Router: A New Paradigm for LLM Routing with Reasoning. [arXiv:2602.02823](https://arxiv.org/abs/2602.02823), 2026.
24. H. Zheng et al. Scheduling LLM Inference with Uncertainty-Aware Output Length Predictions. [arXiv:2604.00499](https://arxiv.org/abs/2604.00499), 2026.
25. Y. Shi, J. Li, Y. Liu. CARTA: Coordinating Session Admission, Context Compaction, and Cache Eviction for Memory-Constrained LLM Agent Serving. [arXiv:2612.14381](https://arxiv.org/abs/2612.14381), 2026.
26. M. Z. Pan, S. Yang, N. Arabzadeh, W.-L. Chiang, I. Stoica, M. Zaharia. HarnessTax: How Much Does the Harness Matter for Coding Agents? [arXiv:2612.05657](https://arxiv.org/abs/2612.05657), 2026.
27. Y. Fu, H. Zhong, D. Huang, Y. Lu. FLARE: Fine-Grained Length-Aware Routing for Resource-Efficient Heterogeneous LLM Serving. *ACL* 2026, 22249–22266. [doi:10.18653/v1/2026.acl-long.1018](https://doi.org/10.18653/v1/2026.acl-long.1018)
28. Z. Liu, Y. Zheng, F. Kong, Z. Zhao. QUARTZ: Quantile-Aware Routing and Queueing for TTFT SLOs in LLM Serving. *Findings of ACL* 2026, 37886–37896. [doi:10.18653/v1/2026.findings-acl.1888](https://doi.org/10.18653/v1/2026.findings-acl.1888)
29. J. Baumann, V. Padmakumar, X. Li, J. Yang, D. Yang, S. Koyejo. SWE-chat: Coding Agent Interactions From Real Users in the Wild. [arXiv:2604.20779](https://arxiv.org/abs/2604.20779), 2026. The paper of the main dataset; [datasets/README.md](../datasets/README.md) lists every source and license.

## Appendix: Reproduction

```
go test ./...                                                            # simulator and policies
scripts/evaluate.sh test "test-early,test-later" 3000 42 build/heldout   # about 8 minutes, 4 workers
python experiments/analyze.py build/heldout results/heldout              # about 5 minutes
scripts/followup.sh build/followup && python experiments/followup.py build/followup results/followup
scripts/performance.sh                                                   # on a quiet machine
python scripts/cite_numbers.py && python scripts/figures.py && python scripts/report.py
```

- [REPRODUCIBILITY.md](../REPRODUCIBILITY.md) lists versions, seeds, hashes and expected output.
- `report/numbers.json` gives the source file and row of every result quoted here. The three language editions are filled from that one file.
- `evidence/` holds the frozen hashes, the per-group rows behind each interval, and a list of what changed after each freeze.
- `studies/v0.1/` is the original simulation study, unchanged. Its results are historical and are not mixed with these.

**AI assistance.** Claude, an AI model by Anthropic, was used for programming, analysis and drafting under the author's direction.
