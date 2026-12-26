# Licenses

The text, figures, scripts and simulator are by Samson Liu and released under the MIT license ([LICENSE](LICENSE)), except for:

| Material | Where | Origin and license |
| --- | --- | --- |
| SWE-chat features | `datasets/features/swechat.csv.gz`, `datasets/events.csv` | derived from SWE-chat (`SALT-NLP/SWE-chat`, read through `cfahlgren1/SWE-chat`), made available under the [ODC Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/) |
| pi features | `datasets/features/pi.csv.gz`, `datasets/events.csv` | derived from eight `thomasmustier/*-sessions` sets and `moikapy/0xKobolds`, MIT, and `dacorvo/transformers-coding-session-pi-traces`, Apache-2.0 |
| AgentLogs features | `datasets/features/agentlogs.csv.gz` | derived from `risenlab/agentlogs`, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Router patches | `integration/patches/` | changes to vLLM Semantic Router, Apache-2.0, offered under that license |
| Reimplemented decision rules | `algorithms/`: I-utility and what builds on it, B-widest | written for this study after that project's session policy and its pull request #9261, Apache-2.0 |
| The original study | `studies/v0.1/` | see its own [LICENSES.md](studies/v0.1/LICENSES.md) |

**Changes to the data.** Every log was reduced to times, token counts, prefix lengths and event marks. Names, text, paths and
identifiers were removed. Exact revisions are in `datasets/revisions.json`. The results and fitted parameters in `data/` and
`results/` were computed from these features.

The Apache-2.0 text is in [LICENSE-APACHE-2.0](LICENSE-APACHE-2.0). Prices are facts from the pages listed in
[references/pricing.md](references/pricing.md). Python packages used by the scripts are listed in `requirements.txt` and are
not redistributed.
