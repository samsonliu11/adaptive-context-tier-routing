# Prices

USD per million tokens, read from the vendors' own pages on 2026-12-25. Prices change; the results hold for these.

| Model | Window | Input | Cache read | Cache write | Output | Cache life assumed | Source |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Claude Haiku 4.5 | 200K | 1.00 | 0.10 | 1.25 | 5.00 | 5 min | [1] |
| Claude Sonnet 5.6 | 1M | 2.00 | 0.10 | 2.50 | 10.00 | 5 min | [1] |
| GPT-5.4 mini | 400K, input at most 272K | 0.75 | 0.075 | no surcharge | 4.50 | 30 min | [2], [4] |
| GPT-5.4 | 1.05M | 2.50 | 0.25 | no surcharge | 15.00 | 30 min | [3], [4] |
| DeepSeek V4.1 Flash, off-peak | 1M | 0.15 | 0.003 | no surcharge | 0.60 | 1 h | [5] |

- GPT-5.4 charges twice the input and 1.5 times the output price for a prompt above 272K tokens [3].
- Sonnet 5.6 has no long-context surcharge [1].
- DeepSeek doubles its prices at peak hours [5]. It keeps an unused cache for "a few hours to a few days" [6]; the simulator uses one hour.

1. <https://platform.claude.com/docs/en/about-claude/pricing>
2. <https://developers.openai.com/api/docs/models/gpt-5.4-mini>
3. <https://developers.openai.com/api/docs/models/gpt-5.4>
4. <https://developers.openai.com/api/docs/guides/prompt-caching>
5. <https://api-docs.deepseek.com/quick_start/pricing>
6. <https://api-docs.deepseek.com/guides/kv_cache>

## Two errors in the preregistered pools

Both were found while checking this table, after the held-out evaluation. The preregistered results stand as run;
`results/posthoc_pools.csv` repeats the comparisons with the corrections.

- **R-openai** lets GPT-5.4 mini take prompts up to its 400K window. The model page caps input at 272K tokens. Corrected
  pool: `R-openai-maxin`.
- **R-anthropic** counts the same tokens for both models. Source [1] says Claude 4.7 and later produce about 30% more
  tokens for the same text. Corrected pool: `R-anthropic-tok30`, which charges 1.3 times Sonnet's prices and divides its
  window by 1.3.

## Synthetic pools

S-mono, S-steep and S-widecheap are made up, for control over the price structure. Cache reads cost 0.1, cache writes
1.25 and output 5 times the input price; caches last 5 minutes.

| Pool | 32K | 128K | 256K | 1M |
| --- | ---: | ---: | ---: | ---: |
| S-mono | 0.10 | 0.30 | 0.80 | 2.00 |
| S-steep | 0.10 | 0.30 | 0.80 | 8.00 |
| S-widecheap | 0.50 | 0.80 | 1.00 | 0.15 |
