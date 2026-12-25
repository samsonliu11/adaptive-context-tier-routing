# Licenses

The text, figures, scripts and simulator are by Samson Liu and released under the MIT license ([LICENSE](LICENSE)), except for:

| Material | Where | Origin and license |
| --- | --- | --- |
| Trace features | `data/trace_features.csv.gz`, and results derived from them | extracted from `semianalysisai/cc-traces-weka-with-subagents-060526` (SemiAnalysis), revision `8a5df339ba3c31a48dd79a2f5ceb81e08679266b`, Apache-2.0. Changed: reduced to times, token counts and prefix lengths per request |
| Two test files and their output | `tests/upstream/` | run against vLLM Semantic Router at `56168028e`, Apache-2.0; the outputs come from that project's functions |
| Reimplemented decision rules | `sim/policy.go`, policies A, U and V | written for this study after that project's code, Apache-2.0 |

The Apache-2.0 text is in [LICENSE-APACHE-2.0](LICENSE-APACHE-2.0). Prices are facts from the vendors' pages listed in [references/pricing.md](references/pricing.md).
