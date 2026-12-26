# Adaptive context-tier routing

A router that serves one agent session from several models may start a tool loop on a model whose context window the loop
then outgrows. The request is refused and the client compacts its history. Is it worth paying for a wider model to avoid that?

This repository answers offline, with recorded coding sessions, for
[vLLM Semantic Router](https://github.com/vllm-project/semantic-router). It is independent work and not part of that project.

**Short answer: record the risk, but do not route on it yet.**

- **A refusal costs little that the bill does not show.** From 902 recorded compactions: about 86 seconds of waiting, or $0.17
  at the router's own price of time.
- **The risk can be forecast.** A logistic forecast beats a plain growth curve on all five held-out sets.
- **Acting on it does not pay at that cost.** At vendor list prices no policy was measurably cheaper than picking the cheapest
  model that fits, each time. The main policy breaks even at $5.03 per refusal on Claude prices and $24.59 on GPT prices.
- **It can pay elsewhere.** If a refusal costs you $10 on Claude prices, the main policy saves 22%. At $2 it costs 14% more.
- **The elaborate policy did not beat the simple one**, and neither did a corrected follow-up.

![Cost against stateless routing as a refusal gets more expensive](figures/fig07_breakeven.png)

All costs are simulated from list prices. None is a bill. No model was called and answer quality was not measured.

## Read

| | |
| --- | --- |
| Report | [English](report/report.en.md) ([PDF](report/report.en.pdf)), [简体中文](report/report.zh-CN.md) ([PDF](report/report.zh-CN.pdf)), [繁體中文](report/report.zh-TW.md) ([PDF](report/report.zh-TW.pdf)) |
| Router option, off by default | [integration/README.md](integration/README.md) and three patches |
| Proposal and comment draft, not posted | [integration/proposal.md](integration/proposal.md) |
| Data, sources and licenses | [datasets/README.md](datasets/README.md) |
| How to repeat everything | [REPRODUCIBILITY.md](REPRODUCIBILITY.md) |
| Versions | [CHANGELOG.md](CHANGELOG.md) |

## Try

Needs Go 1.27. The simulator has no other dependency.

```
go build -o bin/actr ./experiments/actr
bin/actr run -trace datasets/features/pi.csv.gz -client data/client.json -tuned data/tuned.json -risk data/risk.json \
  -restore -by cluster -pools R-anthropic-tok30 -policies A-stateless,J-utility+risk -loss 0.17,2,10
```

## Contents

| | |
| --- | --- |
| `src/actr/` | requests, models, session state, forecasts |
| `algorithms/` | the policies |
| `simulator/` | replay engine, client, prices, synthetic workloads, offline optimum |
| `experiments/` | frozen plans, tuning, analysis, the `actr` command |
| `datasets/` | numeric features of public agent logs, and the scripts that made them |
| `data/` | fitted and tuned parameters |
| `integration/` | patches, logs and results for the router |
| `results/`, `evidence/` | results, frozen hashes, rows behind every interval |
| `report/`, `figures/`, `references/` | report sources, figures, prices, literature, upstream state |
| `studies/v0.1/` | the original simulation study, unchanged |
| `tests/` | invariants, robustness, fuzzing |

## License

[MIT](LICENSE), with the exceptions in [LICENSES.md](LICENSES.md). To cite, see [CITATION.cff](CITATION.cff).

Claude, an AI model by Anthropic, was used for programming, analysis and drafting under the author's direction.
