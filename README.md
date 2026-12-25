# Cost-aware context-tier routing for long agent sessions

When a long agent session shrinks from 180K tokens to 2K, should the router keep it on a wide, costly model? This project
answers that offline, for [vllm-project/semantic-router](https://github.com/vllm-project/semantic-router), with thirteen
policies, twenty synthetic scenarios and public agent traces.

**Short answer: leave the defaults alone.**

- **On real traces, routing each request afresh is cheapest** at an assumed loss of $0.50 per refused tool loop. Holding the
  widest tier, as [#9261](https://github.com/vllm-project/semantic-router/pull/9261) does, costs 8% to 40% more.
- **If a deployment wants the protection, pricing the risk can be cheaper than holding:** 18% to 29% cheaper on a made-up
  pool with tight windows, equal with Claude Haiku 4.5 and Sonnet 5.6, and no help with GPT-5.4.
- **That needs one added term and no new session state.** The more elaborate policy planned as the proposal did not beat it.
- **The key number is assumed.** Nobody has measured what a refused loop costs a user, and the answer depends on it.

![Cost against forced compactions](figures/fig1_cost_risk_frontier.png)

## Contents

| | |
| --- | --- |
| [report/report.md](report/report.md) | the report |
| [report/summary.zh-CN.md](report/summary.zh-CN.md) | 中文摘要 |
| [ABSTRACT.md](ABSTRACT.md) | one-page abstract |
| [upstream-drafts/](upstream-drafts/) | a comment for #8533, a feature request and a note for #9261; none is posted |
| [PREREGISTRATION.md](PREREGISTRATION.md) | the analysis plan, frozen before the held-out runs |
| [REPRODUCIBILITY.md](REPRODUCIBILITY.md) | how to repeat everything |
| `sim/` | the simulator, in Go without dependencies |
| `scripts/` | data extraction, tuning, experiments, analysis, figures |
| `data/`, `results/`, `figures/` | inputs, raw and derived results, figures |
| `evidence/`, `references/` | upstream state, freeze record, prices, literature |

The project is separate from every pull request branch. It changes nothing in the router.

License: [MIT](LICENSE), with the exceptions in [LICENSES.md](LICENSES.md).
