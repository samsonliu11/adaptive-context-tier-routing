# Prices

USD per million tokens, from the vendors' own pages. Claude prices were read again on 2026-12-26; GPT-5.4 and DeepSeek
prices were read on 2026-12-25 ([v0.1](../studies/v0.1/references/pricing.md)). They are list prices. No cost in this
repository is a bill.

| Model | Window | Input | Cache read | Cache write | Output | Cache life assumed | Used for |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Claude Haiku 4.5 | 200K | 1.00 | 0.10 | 1.25 | 5.00 | 5 min | pools |
| Claude Haiku 5.5 | 1M | 0.10 | 0.01 | 0.125 | 0.50 | 5 min | pool `R-anthropic-now` |
| Claude Sonnet 5.5, 5.6 | 1M | 2.00 | 0.10 | 2.50 | 10.00 | 5 min | pools, compaction cost |
| Claude Sonnet 4.x | 200K or 1M | 3.00 | 0.30 | 3.75 | 15.00 | – | compaction cost |
| Claude Opus 5.5, 5.6 | 1M | 4.00 | 0.20 | 5.00 | 20.00 | – | compaction cost |
| Claude Opus 4.5 to 4.8, 5 | 200K or 1M | 5.00 | 0.50 | 6.25 | 25.00 | – | compaction cost |
| Claude Opus 4.1 | 200K | 15.00 | 1.50 | 18.75 | 75.00 | – | compaction cost |
| GPT-5.4 mini | 400K, input at most 272K | 0.75 | 0.075 | no surcharge | 4.50 | 30 min | pools |
| GPT-5.4 | 1.05M | 2.50 | 0.25 | no surcharge | 15.00 | 30 min | pools |
| DeepSeek V4.1 Flash, off-peak | 1M | 0.15 | 0.003 | no surcharge | 0.60 | 1 h | pool `R-mixed` |

- Haiku 5.5 charges five times these prices for a prompt above 100K tokens. GPT-5.4 charges twice the input and 1.5 times
  the output price above 272K.
- Claude 4.7 and later count about 30% more tokens for the same text. `R-anthropic-tok30` therefore charges 1.3 times
  Sonnet's prices per Haiku-counted token and divides its window by 1.3.

Sources: <https://platform.claude.com/docs/en/about-claude/pricing>,
<https://developers.openai.com/api/docs/models/gpt-5.4-mini>, <https://developers.openai.com/api/docs/models/gpt-5.4>,
<https://developers.openai.com/api/docs/guides/prompt-caching>, <https://api-docs.deepseek.com/quick_start/pricing>.

## Pools

`simulator/pools.go` is the source. Main pools are in bold.

| Pool | Models | Why |
| --- | --- | --- |
| **`R-anthropic-tok30`** | Haiku 4.5, Sonnet 5.6 with 30% more tokens | list prices, window 200K against 1M |
| **`R-openai-maxin`** | GPT-5.4 mini at 272K input, GPT-5.4 | list prices, threshold surcharge |
| **`S-mono`** | made-up 32K, 128K, 256K and 1M tiers at $0.10, $0.30, $0.80 and $2.00 | price rises with the window |
| `R-anthropic`, `R-openai` | v0.1's versions, which ignored the tokenizer and the input limit | comparison with v0.1 |
| `R-anthropic-now` | Haiku 5.5, Sonnet 5.6 | equal windows: nothing to decide |
| `R-mixed` | Haiku 4.5, DeepSeek V4.1 Flash | the wide model is the cheap one |
| `S-steep`, `S-widecheap`, `S-flat`, `S-narrowcache`, `S-two` | made up | other price shapes |
