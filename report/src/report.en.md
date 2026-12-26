# Cost-Aware Adaptive Context-Tier Routing for Long-Running LLM Agent Sessions

An offline study of pricing context overflow with recorded coding sessions, and a shadow-mode option for vLLM Semantic Router.

Samson Liu. Version 1.0.0, 26 December 2026.

Every cost in this report is simulated from list prices. None is a bill. No model was called, and no answer quality was measured.

## Abstract

A router that serves one agent session from several models can start a tool loop on a model whose context window the loop then outgrows. The request is refused and the client has to compact its history. Upstream's session policy prices tokens, caches, latency and switching, but not this risk. We add the missing term, the chance of overflow times its loss *K*, and ask whether it pays.

We use {{d.all.requests}} recorded requests from {{d.all.sessions}} public agent sessions, split by repository and date, and {{held.synthetic}} synthetic sessions. The plan, code and tuned parameters were hashed before any held-out run.

- **The loss is small.** From {{c.events}} recorded compactions we estimate that a compaction inside a loop costs {{c.loop.gross}} in tokens, which the bill already shows, and {{c.loop.wait}} seconds of waiting. At upstream's price of time that is {{k.measured}}, about a third of the $0.50 assumed in our first version.
- **The risk can be forecast.** A logistic forecast beats a plain growth curve on all five held-out sets.
- **The forecast does not pay.** At {{k.measured}} and vendor list prices, no policy is measurably cheaper than stateless routing on recorded sessions. The main policy breaks even at {{be.cl.M}} on Claude prices and {{be.gp.M}} on GPT prices, {{be.cl.times}} and {{be.gp.times}} times the measured loss. On Claude prices it costs {{m.cl.2.abs}} more than stateless routing at $2, and {{m.cl.10.abs}} less at $10.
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

The short answers are {{k.measured}}, yes, no at any loss we could measure, and yes.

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

**A region where O does nothing.** If *K* ≤ *n*Δ(*m*) for every model except the widest, the loss of each of them is zero. O then differs from upstream's utility only through the chance of outgrowing the widest model. With a 32K output reserve, *n*Δ is {{relief.cl}} for Haiku 4.5 and {{relief.gp}} for GPT-5.4 mini. As this predicts, O had exactly the cost and refusals of upstream's utility on every follow-up set, up to $1 on Claude prices and up to $10 on GPT prices. So at {{k.measured}} O does nothing on these pools.

**Equal windows.** If all windows are equal, all chances are equal and the added term changes no ranking. With Haiku 4.5 replaced by Haiku 5.5, which has a 1M window, the largest difference between M and stateless routing on any recorded set is {{now.max}}.

**Skipping forecasts safely.** A wider window never has the higher chance of overflow. The least favourable case for model *a* against *b* is therefore equal chances if *W(a)* ≥ *W(b)*, and 1 against 0 otherwise. If *a* wins in that case against every other model, the forecast cannot change the choice and is skipped. Tests confirm that this changes no decision.

**No worst-case guarantee.** J, M and O have none. Section 14 reports what an adversary achieves.

**Work per decision.** For *k* models, J and L need O(*k*) forecasts and O needs O(*k*²) price lookups. M prices 14 possible loop sizes per model and needs up to O(14 *k*²). State is constant.

## 7. Experimental Setup

**Simulator.** A Go program replays each session request by request. It tracks which prefix each model has cached and for how long, applies the hard constraints, keeps loops on their model, and lets the client compact after a refusal as recorded clients do. It reproduces version 0.1's results exactly when given that version's settings.

**Prices.** Three pools carry the conclusions: Claude Haiku 4.5 with Sonnet 5.6, GPT-5.4 mini with GPT-5.4, and S-mono, four made-up tiers whose price rises with the window. Nine more are used for checks. The Claude pool charges Sonnet 1.3 times per token, since newer Claude models count about 30% more tokens for the same text. [references/pricing.md](../references/pricing.md) has every price and its source.

**Client compactions.** Recorded clients compacted at their own model's limit. Inside a tool loop, the simulator undoes this, because a router with other models would have met the longer prompt.

**Protocol.** Policies and forecasts were tuned on train and dev and compared on validation. Then the plan, the code and the parameters were hashed, and the held-out sets were run once. No third party has timestamped the hashes. The follow-up had its own plan, hashes and split.

**Statistics.** Repository groups are the unit of analysis: {{test.groups}} on the test split. Intervals are 95% percentile bootstraps over groups with 10,000 resamples. Tests are two-sided sign-flip tests on paired group totals with 20,000 flips, with Holm's correction over the confirmatory family.

## 8. Dataset Description

*Table 1. What was kept and what was left out.*

| | SWE-chat | pi | AgentLogs |
| --- | ---: | ---: | ---: |
| Repositories | {{cells:data.repositories}} |
| Sessions | {{cells:data.sessions}} |
| Requests | {{cells:data.requests}} |
| User instructions | {{cells:data.instructions}} |
| Input tokens, billions, cached ones included | {{cells:data.tokens_in}} |
| Output tokens, millions, as recorded | {{cells:data.tokens_out}} |
| Output tokens, millions, repaired | {{cells:data.repaired}} |
| Compactions, automatic + manual | {{cells:data.compactions}} |
| Context-overflow errors | {{cells:data.overflow}} |
| Failed / all tool results | {{cells:data.failed}} |
| Left out: copied or duplicate requests | {{cells:data.copied}} |
| Left out: answers without usage | {{cells:data.nousage}} |

A dash means that the source does not record the field.

SWE-chat [29] holds real sessions of open-source developers, mostly with Claude Code. The copy we used leaves out 707 of its 5,850 transcripts, in formats its viewer cannot show. pi is another agent, used with other models. AgentLogs holds cloud agents with one instruction per session. The licenses are ODC-BY, MIT or Apache-2.0, and CC-BY-4.0. This report contains information from [SWE-chat](https://huggingface.co/datasets/SALT-NLP/SWE-chat), which is made available under the [ODC Attribution License](https://opendatacommons.org/licenses/by/1-0/).

Only numbers were kept: times, token counts, prefix lengths and event marks. The repository contains no prompt, answer, tool output, path or name. Sessions and repositories carry sequence numbers instead of their identifiers. This is not full anonymity: whoever holds a public source can match its token counts to a row. Every SWE-chat and pi log was read twice with the same result, and no line failed to parse.

*Table 2. Splits of SWE-chat. Repositories that share an owner or a developer are in one group, and a group is in one split only.*

| Split | Groups | Sessions | Requests |
| --- | ---: | ---: | ---: |
{{rows:splits}}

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
| Claude Code, automatic | {{cells:compaction.auto}} |
| … of these inside a loop | {{cells:compaction.loop}} |
| Claude Code, manual | {{cells:compaction.manual}} |
| pi with Claude models | {{cells:compaction.pi}} |

**Observed directly:** prompt sizes before and after, the time until the next request, and what later requests read from the cache. **Inferred:** the summary call, which the logs do not show. We price it as a read of the history, cached if the cache should still be warm, plus a summary of the recorded length.

- An automatic compaction costs {{c.auto.gross}} in tokens and saves {{c.auto.saved_per_request}} on each later request. Half are repaid within {{c.auto.repaid_after}} requests, and half are followed by at least {{c.auto.requests_after}}. In tokens, a compaction usually *saves* money.
- What the bill does not show is the wait. Inside a loop it is {{c.loop.wait}} s {{c.loop.wait.ci}}, which at $0.002 per second is **{{k.measured}}** {{k.range}}. The median is {{c.loop.wait.p50}} s. We left out {{c.loop.wait.left}} of {{c.loop.n}} waits: those above ten minutes, when nobody may have been waiting, and those with a clock error. With the long ones the mean is {{c.loop.wait.all}} s, or {{k.all}}.
- The share of failed tool calls did not change measurably: {{c.failed.before}} before, {{c.failed.after}} after, difference {{c.failed.ci}}. Files read a second time rose from {{c.read_again.before}} to {{c.read_again.after}}. Their tokens are in the table.

**These are not causal estimates.** Claude Code compacts ahead of its limit by its own rule, so most of these events were not overflows. A few real overflow errors exist: in pi's logs, {{c.pi.refused}} requests were refused, and the client compacted and went on in {{c.pi.went_on}} cases. We use the recorded compactions to describe what a client does after a refusal. We do not claim that a routing decision would have caused exactly this cost.

**Compared with version 0.1.** That version assumed $0.50 and swept *K* from $0 to $100. The measured {{k.measured}} is at the low end. It depends on the price of time: at $60 per hour instead of upstream's $7.20, the same wait is worth {{k.wage}}. Lost work, broken plans and user annoyance are not measured and may matter more.

### 10.2 Forecasts

*Table 4. Forecasts at the start of a loop, over all windows it could be served on. Lower Brier scores and ECE are better.*

| Set | Forecasts | Overflow rate | Brier, curve | Brier, logistic | Difference and 95% interval | Brier, boosted trees | ECE, curve | ECE, logistic |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
{{rows:forecast}}

The logistic forecast beats the curve on all five sets. Boosted trees are no better than the logistic model. Both forecasts understate the largest risks (Figure 3), most of all on AgentLogs, whose single long loops look unlike the training data.

![Calibration on five held-out sets](../figures/fig04_calibration.png)

*Figure 3. Calibration. Each point is a tenth of the forecasts.*

### 10.3 Routing

*Table 5. Difference in J from stateless routing on the test split. The last column is the Holm-corrected p-value of M.*

| Pool | *K* | B widest | I utility | J one term | M whole loop, 95% interval | p |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
{{rows:main}}

- **At the measured loss nothing is measurably better than stateless routing at list prices.** This holds for every policy, list-price pool and recorded set. On both main list-price pools M makes practically the same choices, and on S-mono it costs {{m.sm.0.17.abs}} more. Over all {{small.cells}} combinations, made-up prices included, the largest gain is {{small.best}}, for B on AgentLogs with S-mono.
- **At $2 the Claude and the made-up pool disagree.** M costs {{m.cl.2.abs}} more than stateless routing on Claude prices and {{m.sm.2.abs}} less on S-mono. Only the second survives correction.
- **At $10 M helps on two pools** ({{m.cl.10}} and {{m.sm.10}}) and costs more on the third ({{m.gp.10}}), although that is not significant after correction.
- **Against upstream's utility the picture is the same.** Up to $0.50 on the two main list-price pools, M differs from it by at most {{p3.small}}. After correction M is better at $10 on Claude prices ({{p3.cl.10}}) and at $2 and $10 on S-mono ({{p3.sm.2}} and {{p3.sm.10}}). No other difference is significant.

No policy broke a hard constraint in any run.

![Policies at three losses](../figures/fig05_policies.png)

*Figure 4. All policies on the test split at Claude prices.*

*Table 6. Loss at which each policy breaks even with stateless routing.*

| Pool | B widest | H quantile | J one term | M whole loop | M over measured loss | Hourly value of waiting at M's break-even |
| --- | --- | --- | --- | --- | ---: | ---: |
{{rows:breakeven}}

Waiting would have to be worth {{be.cl.hour}} an hour before M paid on Claude prices, and {{be.gp.hour}} on GPT prices. On S-mono {{be.sm.hour}} is enough, which is within the range of a developer's wage. Whether the term pays therefore depends on the price list more than on the forecast.

![Break-even](../figures/fig07_breakeven.png)

*Figure 5. J against stateless routing as the loss grows from $0.01 to $100. Bands are 95% intervals.*

![Cost against refusals](../figures/fig03_pareto.png)

*Figure 6. Every refusal avoided is paid for in tokens. J\* knows the next loop.*

### 10.4 Is the complex policy worth it?

*Table 7. M against J on the test split.*

| Pool | *K* | Difference and 95% interval | p | p, corrected |
| --- | ---: | --- | ---: | ---: |
{{rows:mj}}

No. M prices the whole loop and needs a 14-way expectation per model. None of its advantages over the one-term policy J survives correction. By the rule fixed in the plan, the simple form is the one to propose.

### 10.5 Follow-up

*Table 8. O-netloss against stateless routing. Only `unused` confirms; the other rows were seen before O was designed.*

| Set | Pool | *K* = $0.17 | $2 | $5 | $10 |
| --- | --- | --- | --- | --- | --- |
{{rows:follow}}

The plan had three tests on the unused split. **O failed the first.** It was expected to beat J at $2 on Claude prices and at $10 on GPT prices, and was {{f1}} {{f1.ci}} and {{f1.gp}} against it. It passed the other two. At three settings where J gains, no interval of O against J reaches 5%; the highest ends at {{f2.high}}. On the two main list-price pools O cost at most {{o.worst}} more than stateless routing, where the plan allowed 2%. At $10 on Claude prices it reached {{o.cl.10}} {{o.cl.10.ci}}. Its weakest result elsewhere is {{o.agent}} on AgentLogs at $5, with an interval that includes zero. On S-mono it is not harmless: at {{k.measured}} it costs more than stateless routing on five of the six recorded sets, by up to {{o.mono}}, with intervals above zero. We use O in the router because it stays inactive at small losses on list prices, not because it is best.

### 10.6 Transfer

*Table 9. M against stateless routing on the other recorded sets.*

| Set | Pool | *K* = $0.17 | $2 | $10 |
| --- | --- | --- | --- | --- |
{{rows:transfer}}

The pattern repeats: nothing at the measured loss, mixed results in between, gains at $10 on Claude prices and S-mono. At $2 the largest extra cost is on AgentLogs.

*Table 10. All synthetic scenarios together, at S-mono prices. `synthetic-transfer` uses the forecast fitted on real sessions.*

| Sessions | *K* | B widest | J one term | M whole loop |
| --- | ---: | --- | --- | --- |
{{rows:synthetic}}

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
{{rows:suites}}

Two tests fail on unmodified `main` on our machine too: one lacks a TLS root, one compares compressed bytes that differ under Go 1.27. The additional failure in the last row is a fault in #9261 itself, which removes every model from some workflows and Fusion quorums. It occurs with the option on or off and disappears with a fix developed separately. [integration/README.md](../integration/README.md) has the details.

## 11. Ablation Studies

*Table 12. Change in J when one part of M is changed. An asterisk marks a 95% interval that excludes zero, without correction.*

| Variant of M | Claude $2 | Claude $10 | GPT $2 | GPT $10 | S-mono $2 | S-mono $10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No overflow term | {{cells:ablation.no overflow term}} |
| One added term, curve (this is J) | {{cells:ablation.added term, curve}} |
| One added term, logistic | {{cells:ablation.added term, logistic}} |
| Whole loop, curve forecast only | {{cells:ablation.forecast from the curve only}} |
| Forecast without the session's past | {{cells:ablation.forecast without the session's past}} |
| Interval instead of a point forecast | {{cells:ablation.interval, z=1}} |
| Counting 10 requests after the loop | {{cells:ablation.10 requests after the loop}} |
| Counting 40 requests after the loop | {{cells:ablation.40 requests after the loop}} |
| Switching margin $0.10 | {{cells:ablation.margin $0.10}} |
| Never skipping the forecast | {{cells:ablation.gate off}} |

- **The overflow term decides everything.** Without it M is better at $2 on Claude prices and far worse at $10.
- **The better forecast buys little.** Replacing it with the curve, or removing the session's past, helps in some cells and hurts in others.
- **What M leaves out matters more.** Counting the cheaper requests after a compaction lowers J in every pool at $2. This led to O.
- **Skipping forecasts is free.** It saves {{gate.low}} to {{gate.high}} of them and changes nothing.

## 12. Sensitivity Analysis

*Table 13. M against stateless routing when one assumption changes.*

| Assumption | Claude $0.50 | Claude $10 | GPT $0.50 | GPT $10 | S-mono $0.50 | S-mono $10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| No output reserve | {{cells:sensitivity.reserve-0}} |
| 8K reserve | {{cells:sensitivity.reserve-8000}} |
| 64K reserve | {{cells:sensitivity.reserve-64000}} |
| 128K reserve | {{cells:sensitivity.reserve-128000}} |
| Loops may change model | {{cells:sensitivity.unlocked}} |
| Client compactions as recorded | {{cells:sensitivity.recorded}} |
| Refused requests lose no history | {{cells:sensitivity.keep}} |
| Exact knowledge of the caches | {{cells:sensitivity.exact}} |
| Version 0.1's client | {{cells:sensitivity.client-v01}} |

On the two main list-price pools M never beats stateless routing at $0.50, whatever the assumption. S-mono is less stable: with a 64K reserve, M gains there already at $0.50. On the list-price pools a larger reserve also makes refusals more common.

![Model changes](../figures/fig06_transitions.png)

*Figure 7. Pricing refusals adds moves between models. On Claude prices, very large losses make both policies settle on the wide model, and the moves stop.*

## 13. Scalability Analysis

*Table 14. Time per decision in microseconds, on a laptop with other work running.*

| Policy | P50 | P95 | P99 | P99.9 | P50 with 32 models | Allocations | Bytes per session |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{{rows:overhead}}

*Table 15. Decisions per second against a locked, sharded session store.*

| Policy | Sessions | 1 worker | 2 | 4 | 8 | Speed-up |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{{rows:throughput}}

*Table 16. The router's session policy per instruction.*

| Mode | Median, µs | Bytes | Allocations |
| --- | ---: | ---: | ---: |
{{rows:router}}

![Decision time](../figures/fig08_latency.png)

*Figure 8. Decision time offline and in the router.*

![Memory](../figures/fig09_memory.png)

*Figure 9. Policy state grows with the number of sessions, not with their length.*

Each throughput cell is one run on a busy laptop, so a speed-up above the number of workers is noise. The costs are negligible next to a model call that takes seconds. At the median M takes {{lat.ratio}} times as long as J, another reason to prefer J's form.

## 14. Failure Cases

- **Workloads where M loses.** On {{syn.worse}} of {{syn.scenarios}} synthetic scenarios M is worse than stateless routing at $0.50 with an interval above zero. The worst are retrieval ({{syn.21-retrieval}}), adversarial demand ({{syn.17-adversarial}}) and expensive wide models ({{syn.15-expensive-wide}}).
- **Medium losses at list prices.** At $2 on Claude prices, M avoids refusals ({{ref.a.cl.2}} → {{ref.m.cl.2}} per 1,000 requests) but pays more for them than they cost ({{cost.a.cl.2}} → {{cost.m.cl.2}}).
- **Knowing more can be worse.** J\*, which knows the next loop exactly, is still worse than stateless routing at $2 on Claude prices. It avoids each refusal and ignores that a compaction makes later requests cheaper.
- **Distance from the optimum.** At $10 on Claude prices, regret is {{reg.a.cl.10}} for stateless routing, {{reg.j.cl.10}} for J and {{reg.m.cl.10}} for M. At $0.50 stateless routing is within {{reg.a.cl.0.5}}.

![Synthetic scenarios](../figures/fig10_failures.png)

*Figure 10. M on each synthetic scenario at $0.50.*

*Table 17. Largest cost against the offline optimum that an adversary found, at K = $0.50.*

| Policy | Claude | GPT | S-mono | Two made-up tiers |
| --- | ---: | ---: | ---: | ---: |
{{rows:adversary}}

The adversary raises demand as soon as a policy steps down, or tries random phase lengths. Stateless routing is the most robust. These are the worst cases found, not bounds.

**A bug found late.** Fuzzing for this report showed that M returned no model when it was offered one that the prompt already exceeded. The simulator never offers such a model. After the fix, a full rerun reproduced {{recheck.same}} of {{recheck.files}} result files, with equal counts and amounts equal to the ninth digit.

## 15. Threats to Validity

**Construct.** *K* prices waiting only, at a rate taken from upstream's code. Quality is assumed equal across models. If a wide model also answers better, or a compaction harms the work, the balance changes.

**Internal.** The recorded sessions were produced under their own clients' limits. Undoing compactions inside loops is a reconstruction. Prompt growth after a different routing decision may differ from what was recorded. Output tokens in Claude Code logs are often too low and were repaired from prompt growth.

**External.** The data covers public coding sessions, mostly from one client. Company workloads, other tasks and longer contexts may behave differently. AgentLogs shows that a forecast can be off when loops look different. Prices change, and Section 10 shows how much depends on them.

**Statistical.** The test split has {{test.groups}} repository groups, and a few large ones carry much of the cost. Wide intervals are the result. The absence of a significant difference is not proof of equality.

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

The risk that a tool loop outgrows its model can be forecast cheaply and well. Acting on it does not pay at the loss we could measure, because a compaction mostly pays for itself and the wait is short. It would pay if a refusal cost {{be.cl.M}} or more on Claude prices, or {{be.gp.M}} on GPT prices. We found no evidence that it does.

The result is a small option for the router that records the risk and changes nothing by default, and a table that tells operators when to reconsider.

## References

{{references}}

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
