<!-- Filled by scripts/report.py from report/src/readme.template.md and report/numbers.json. Edit the template, not README.md. -->

<h1 align="center">Cost-Aware Adaptive Context-Tier Routing<br>for Long-Running LLM Agent Sessions</h1>

<p align="center"><strong>An offline study of pricing context overflow, with a shadow-mode option for vLLM Semantic Router</strong></p>

<p align="center">
  Samson Liu<br>
  Technical report · Version 1.0.0 · December 26, 2026<br>
  Independent research, not peer reviewed
</p>

<p align="center">
  <a href="#abstract">Abstract</a> |
  <a href="#main-findings">Findings</a> |
  <a href="#method">Method</a> |
  <a href="#datasets">Datasets</a> |
  <a href="#results">Results</a> |
  <a href="#router-option">Router option</a> |
  <a href="#limitations">Limitations</a> |
  <a href="#reproduction">Reproduction</a> |
  <a href="#downloads">Downloads</a> |
  <a href="#citation">Citation</a>
</p>

<p align="center">
  Report:
  <a href="report/report.en.md">English</a> (<a href="report/report.en.pdf">PDF</a>) |
  <a href="report/report.zh-CN.md">简体中文</a> (<a href="report/report.zh-CN.pdf">PDF</a>) |
  <a href="report/report.zh-TW.md">繁體中文</a> (<a href="report/report.zh-TW.pdf">PDF</a>)
</p>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-blue"></a>
  <a href="https://github.com/samsonliu11/adaptive-context-tier-routing/releases/tag/v1.0.0"><img alt="Release: v1.0.0" src="https://img.shields.io/badge/Release-v1.0.0-blue"></a>
  <a href="REPRODUCIBILITY.md"><img alt="Reproducibility: documented" src="https://img.shields.io/badge/Reproducibility-documented-blue"></a>
</p>

---

## Abstract

A router that serves one agent session from several models can start a tool loop on a model whose context window the loop then
outgrows. The request is refused, and the client has to compact its history. The session policy of
[vLLM Semantic Router](https://github.com/vllm-project/semantic-router) has no term for this risk. We add one, the chance of
overflow times its loss *K*, and ask whether it pays.

We replay 757,431 recorded requests from 15,000 public agent sessions and 100,800 synthetic sessions, under a
plan frozen before the held-out runs. **The main result is negative.** The risk can be forecast, but at the loss we could
estimate, $0.17 per refusal, no policy is measurably cheaper than simple stateless routing at vendor list prices. We recommend
recording the risk in shadow mode and leaving routing as it is.

> [!IMPORTANT]
> Every cost here is **simulated from list prices**. None is a bill. **No model was called**, and answer quality was not measured.
> The router option was tested with mock backends and has never been deployed. This is independent work. It is not part of vLLM
> Semantic Router, and none of its maintainers has endorsed it.

## Main findings

| Question | Answer | Report |
| --- | --- | --- |
| What does a compaction cost beyond the bill? | About $0.17: a mean wait of 86 s inside a tool loop, at the router's own $0.002 per second. This is an estimate, [not a causal effect](#observed-inferred-simulated). | [10.1](report/report.en.md#101-what-a-compaction-costs) |
| Can the overflow be forecast when a loop starts? | Yes. A logistic forecast beats a plain growth curve on all five held-out sets. | [10.2](report/report.en.md#102-forecasts) |
| Does routing on the forecast save money? | **Not at that loss.** At list prices the main policy breaks even at $5.03 per refusal with Claude models and $24.59 with GPT models, 29 and 143 times the estimate. | [10.3](report/report.en.md#103-routing) |
| Is a more complex policy worth it? | No. None of its advantages over the one-term policy survives correction for multiple tests. | [10.4](report/report.en.md#104-is-the-complex-policy-worth-it) |
| Can the router compute the risk without changing anything? | Yes, in tests with mock backends: 24 of 24 combinations behave the same in shadow mode. | [10.7](report/report.en.md#107-in-the-router) |

![Difference in total cost from stateless routing as the loss per refusal grows](figures/fig07_breakeven.png)

*Total cost against stateless routing as the loss per refusal grows. Below zero is better. Bands are 95% intervals.*

## Method

![Where the overflow risk enters the router](figures/fig01_architecture.png)

*The router's request path. The study adds the shaded part.*

For each new instruction, the policy picks the model with the lowest expected cost among those that pass every hard constraint:

```math
J(m,t) = C_{\mathrm{inference}} + C_{\mathrm{cache}} + \lambda\,P_{\mathrm{overflow}}(m)\,C_{\mathrm{overflow}}(m) + \beta\,C_{\mathrm{switch}} + \gamma\,C_{\mathrm{latency}}
```

*C*<sub>overflow</sub> holds only what the bill does not show, because the simulator already charges the tokens of a compaction.

```mermaid
flowchart TB
  A["Public agent logs: three collections<br>reduced to numbers, no text kept"] --> B["Train, dev and validation<br>fit, tune, choose a policy"]
  B --> C["Freeze plan, code and parameters"]
  C --> D["Held-out sets, run once"]
  C --> E["Router option<br>tested with mock backends"]
  D --> F["Follow-up on a split<br>that nothing had read"]
  D --> G["Report in three languages"]
  E --> G
  F --> G
```

### Policies

Difference in total cost from stateless routing on the test split at Claude prices (Haiku 4.5 / Sonnet 5.6). Negative is better.

| Policy | Rule | *K* = $0.17 | $2 | $10 |
| --- | --- | ---: | ---: | ---: |
| A stateless | cheapest model that fits, each time anew | baseline | baseline | baseline |
| B widest | never below the widest window that served the session | +4.9% | +1.2% | −5.3% |
| I utility | upstream's session policy | 0.0% | 0.0% | 0.0% |
| J one term | I plus the chance of overflow times *K* | 0.0% | +14.7% | −22.3% |
| **M whole loop** | prices every way the loop may go; the primary policy | 0.0% | +13.6% | −22.3% |

The report compares nineteen policies, among them two with perfect foresight, and an offline optimum
([rules](report/report.en.md#52-policies), [mathematics](report/report.en.md#6-mathematical-analysis)).

## Datasets

| | SWE-chat | pi | AgentLogs |
| --- | ---: | ---: | ---: |
| Repositories | 186 | 10 | 4,815 |
| Sessions | 5,087 | 809 | 9,104 |
| Requests | 377,055 | 78,994 | 301,382 |
| Input tokens, billions, cached ones included | 47.8 | 7.7 | 23.6 |
| Compactions, automatic + manual | 991 + 75 | 413 | – |
| License | ODC-BY | MIT, Apache-2.0 | CC-BY-4.0 |

- The repository holds **numeric features only**: times, token counts, prefix lengths and event marks. It contains no prompt,
  answer, tool output, path or name.
- Splits separate repositories and dates. The test split has 30 repository groups and 83,911 requests.
- The copy of SWE-chat that we used **leaves out 707 of 5,850 transcripts**, in formats its viewer cannot show.

[datasets/README.md](datasets/README.md) describes sources, exclusions, splits and privacy. [LICENSES.md](LICENSES.md) has the required notices.

## Results

### Routing

*M* against stateless routing on the test split. The last column is Holm's corrected p-value. S-mono is a made-up pool of four models.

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

At the estimated loss, M makes practically the same choices as stateless routing on both list-price pools and costs more on S-mono.
Only results with a small corrected p-value count as significant: the gains at $10 with Claude models and at $2 and $10 on S-mono,
and the *extra* cost on S-mono at $0.17.

### Forecasts

| Set | Forecasts | Overflow rate | Brier, curve | Brier, logistic | Difference and 95% interval | Brier, boosted trees | ECE, curve | ECE, logistic |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| `test` | 22,763 | 5.9% | 0.0375 | 0.0347 | −0.0028 [−0.0052, −0.0009] | 0.0348 | 0.0129 | 0.0118 |
| `test-early` | 19,428 | 5.0% | 0.0300 | 0.0277 | −0.0023 [−0.0036, −0.0008] | 0.0276 | 0.0077 | 0.0029 |
| `test-later` | 27,760 | 4.1% | 0.0287 | 0.0264 | −0.0023 [−0.0039, −0.0009] | 0.0266 | 0.0054 | 0.0023 |
| `pi` | 26,580 | 5.8% | 0.0436 | 0.0398 | −0.0037 [−0.0072, −0.0023] | 0.0399 | 0.0194 | 0.0192 |
| `agentlogs` | 48,141 | 11.8% | 0.0703 | 0.0523 | −0.0180 [−0.0192, −0.0167] | 0.0532 | 0.0710 | 0.0291 |

Lower is better. Both forecasts understate the largest risks.

### What did not work

- **The complex policy M** has no advantage over the one-term policy J that survives correction.
- **The follow-up policy O** failed the first of its three planned tests (+2.2% [+0.7%, +3.5%] against J at $2 with Claude models). It passed the other two.
- **Knowing more can be worse.** With perfect knowledge of the next loop, the one-term policy still loses to stateless routing at $2
  with Claude models, because it ignores that a compaction makes later requests cheaper.
- **6 of 24 synthetic scenarios** are worse with M at $0.50, up to +60.2% on retrieval.
- **Three designs of version 0.1** are kept as rejected policies.

[Failure cases](report/report.en.md#14-failure-cases), [ablations](report/report.en.md#11-ablation-studies) and [changes after the freeze](evidence/changes_after_freeze.md) are documented in full.

<a id="observed-inferred-simulated"></a>

### Observed, inferred, simulated

| Kind | What |
| --- | --- |
| **Observed** in public logs | prompt sizes, cache reads and writes, waits, failed tool calls, overflow errors |
| **Inferred** from them | the summary call of a compaction, shared prefixes, output tokens that Claude Code logs too low |
| **Simulated** | every routing decision, every refusal of a policy, every cost in USD |
| **Measured** on one busy laptop | time per decision, throughput, memory |
| **Not measured** | answer quality, task success, real bills, production traffic |

The $0.17 is an estimate from 305 automatic compactions inside tool loops, less 4 outlying waits. Most of them were not overflows, because the client
compacts ahead of its limit. It prices waiting only. At $60 per hour the same wait is worth $1.44. What a refusal does to the task
itself is unknown, and a larger loss would change the conclusion.

## Router option

[integration/](integration/README.md) holds three patches for vLLM Semantic Router at commit
[`16d403f32146c5a4401e2b9c313f95bdcc34b228`](https://github.com/vllm-project/semantic-router/commit/16d403f32146c5a4401e2b9c313f95bdcc34b228).
They add `overflow_risk` to the session policy, with the modes `disabled` (default), `shadow` and `apply`. They are not merged and have
not been proposed upstream.

Complete `pkg/extproc` test suite:

| Tree | Tests | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: | ---: |
| `main` | 2,911 | 2,906 | 2 | 3 |
| `main` + #9261 | 2,947 | 2,942 | 2 | 3 |
| `main` + this option | 2,916 | 2,911 | 2 | 3 |
| `main` + #9261 + this option | 2,952 | 2,946 | 3 | 3 |

**Failures that exist without this work.** Two tests fail on unmodified `main` on our machine: `TestFallbackHTTPDispatchTrustsTheBackendCA`
lacks a TLS root, and `TestRoutingSessionMatchesExtProcAdapter` compares compressed bytes that differ under Go 1.27. The third failure in
the last row comes from pull request 9261 at `79a3191b4`, the head that we tested. It occurs with the option on or off. That pull
request has since fixed it in `8c5755750`.

> [!NOTE]
> **Shadow validation is not production deployment.** The tests show that shadow mode computes its numbers and leaves responses,
> backend calls and stored memory unchanged, with mock backends on one machine. They do not show how well the forecast fits real
> traffic, what it costs under load, or that `apply` is safe for users.

## Limitations

- No model was called. Quality is assumed equal across models.
- The estimated loss covers waiting only and is not causal.
- The data comes from public coding sessions, mostly from one client. Other work may differ.
- The test split has 30 repository groups, and a few large ones carry much of the cost. A missing significant difference is not proof of
  equality.
- Times come from one laptop with other work running.
- The plan was frozen and hashed, but no third party has timestamped it. The literature search was not systematic.

[Threats to validity](report/report.en.md#15-threats-to-validity) and [limitations](report/report.en.md#16-limitations) in the report say more.

## Installation

| For | Needed |
| --- | --- |
| Simulator and tests | Go 1.27, no other dependency |
| Analysis | Python 3.12 and [requirements.txt](requirements.txt) |
| PDFs | XeLaTeX, Times New Roman, Menlo, Songti SC and TC |

```bash
git clone https://github.com/samsonliu11/adaptive-context-tier-routing
cd adaptive-context-tier-routing
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
go build -o bin/actr ./experiments/actr
```

Tested on macOS only. The numeric features are included, so no dataset has to be downloaded.

## Reproduction

Check every number, table and report against the recorded results, in about two minutes:

```bash
scripts/verify.sh
```

Compare stateless routing with the one-term policy on one dataset, in a few seconds:

```bash
bin/actr run -trace datasets/features/pi.csv.gz -client data/client.json -tuned data/tuned.json -risk data/risk.json \
  -restore -by cluster -pools R-anthropic-tok30 -policies A-stateless,J-utility+risk -loss 0.17,2,10
```

[REPRODUCIBILITY.md](REPRODUCIBILITY.md) lists the commands, times and seeds for the whole study.

**Traceability.** The results in the reports and in the tables above are filled in from [report/numbers.json](report/numbers.json), which names the
source file of each. [scripts/audit.py](scripts/audit.py) and [scripts/audit_tables.py](scripts/audit_tables.py) recompute them from raw rows with
separate code. [evidence/publication-audit.md](evidence/publication-audit.md) records the final audit.

<details>
<summary><strong>Repository contents</strong></summary>

| Path | Contents |
| --- | --- |
| `report/`, `figures/`, `references/` | reports, sources, figures, prices, literature, upstream state |
| `src/actr/`, `algorithms/`, `simulator/` | requests and forecasts, policies, replay engine |
| `experiments/`, `scripts/` | frozen plans, tuning, analysis, checks |
| `datasets/`, `data/` | numeric features with the scripts that made them; fitted and tuned parameters |
| `results/`, `evidence/` | derived results; frozen hashes and the rows behind every interval |
| `integration/` | patches, logs and results for the router |
| `studies/v0.1/` | the original simulation study, unchanged |
| `tests/` | invariants, robustness, fuzzing |

</details>

## Downloads

From [release v1.0.0](https://github.com/samsonliu11/adaptive-context-tier-routing/releases/tag/v1.0.0):

| File | Contents |
| --- | --- |
| [adaptive-context-tier-routing-v1.0.0.zip](https://github.com/samsonliu11/adaptive-context-tier-routing/releases/download/v1.0.0/adaptive-context-tier-routing-v1.0.0.zip) | complete research archive |
| [report.en.pdf](https://github.com/samsonliu11/adaptive-context-tier-routing/releases/download/v1.0.0/report.en.pdf) | report, English |
| [report.zh-CN.pdf](https://github.com/samsonliu11/adaptive-context-tier-routing/releases/download/v1.0.0/report.zh-CN.pdf) | report, Simplified Chinese |
| [report.zh-TW.pdf](https://github.com/samsonliu11/adaptive-context-tier-routing/releases/download/v1.0.0/report.zh-TW.pdf) | report, Traditional Chinese |
| [SHA256SUMS](https://github.com/samsonliu11/adaptive-context-tier-routing/releases/download/v1.0.0/SHA256SUMS) | hash of every file in the archive |
| [RELEASE-SHA256SUMS](https://github.com/samsonliu11/adaptive-context-tier-routing/releases/download/v1.0.0/RELEASE-SHA256SUMS) | hash of every file of the release |

Versions 0.1.0 to 0.9.0 were local milestones and are published as tags. [CHANGELOG.md](CHANGELOG.md) describes them.

## References

The report cites 29 sources, listed in [references/references.md](references/references.md). Closest to this work:

- S. Miao et al. Routing and Cache Retention for Multi-Turn LLM Inference: Theory and Implementation. [arXiv:2611.34584](https://arxiv.org/abs/2611.34584), 2026.
- S. Weinberger, A. Hozez. Token Reduction Is Not Cost Reduction. [arXiv:2607.12161](https://arxiv.org/abs/2607.12161), 2026.
- B. Liu et al. Agentic Coding in the Wild: Characterizing GitHub Copilot Traces at Production Scale. [arXiv:2608.00101](https://arxiv.org/abs/2608.00101), 2026.
- J. Baumann et al. SWE-chat: Coding Agent Interactions From Real Users in the Wild. [arXiv:2604.20779](https://arxiv.org/abs/2604.20779), 2026.

## Citation

```bibtex
@techreport{liu2026contexttier,
  title  = {Cost-Aware Adaptive Context-Tier Routing for Long-Running {LLM} Agent Sessions},
  author = {Liu, Samson},
  year   = {2026},
  month  = dec,
  note   = {Version 1.0.0},
  url    = {https://github.com/samsonliu11/adaptive-context-tier-routing}
}
```

Metadata is in [CITATION.cff](CITATION.cff). Please also cite the [datasets](datasets/README.md).

## License

[MIT](LICENSE), except for the material listed in [LICENSES.md](LICENSES.md): the dataset features keep the licenses of their sources, and the
router patches are Apache-2.0. Corrections are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

Claude, an AI model by Anthropic, was used for programming, analysis and drafting under the author's direction.
