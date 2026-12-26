# Licenses

The text, figures, scripts and simulator are by Samson Liu and released under the MIT license ([LICENSE](LICENSE)). The material
below is not MIT. It is offered under the license named in its row.

| Material | Where | Origin and license |
| --- | --- | --- |
| SWE-chat features | `datasets/features/swechat.csv.gz`, `datasets/events.csv` | [ODC Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/). Derived from [SWE-chat](https://huggingface.co/datasets/SALT-NLP/SWE-chat) by J. Baumann, V. Padmakumar, X. Li, J. Yang, D. Yang and S. Koyejo, read through the public copy [`cfahlgren1/SWE-chat`](https://huggingface.co/datasets/cfahlgren1/SWE-chat) |
| pi features | `datasets/features/pi.csv.gz`, `datasets/events.csv` | MIT for the parts from eight [`thomasmustier/*-sessions`](https://huggingface.co/thomasmustier) sets and [`moikapy/0xKobolds`](https://huggingface.co/datasets/moikapy/0xKobolds); Apache-2.0 for the part from [`dacorvo/transformers-coding-session-pi-traces`](https://huggingface.co/datasets/dacorvo/transformers-coding-session-pi-traces) |
| AgentLogs features | `datasets/features/agentlogs.csv.gz` | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Derived from the [AgentLogs dataset](https://huggingface.co/datasets/risenlab/agentlogs) by RISEN Lab, licensed under CC BY 4.0 |
| Router patches | `integration/patches/` | changes to vLLM Semantic Router, Apache-2.0, offered under that license |
| Reimplemented decision rules | `algorithms/`: I-utility and what builds on it, B-widest | written for this study after that project's session policy and its pull request #9261, Apache-2.0 |
| The original study | `studies/v0.1/` | see its own [LICENSES.md](studies/v0.1/LICENSES.md) |

**Notice.** The reports, figures, `data/`, `results/` and `evidence/` contain information from
[SWE-chat](https://huggingface.co/datasets/SALT-NLP/SWE-chat), which is made available under the
[ODC Attribution License](https://opendatacommons.org/licenses/by/1-0/).

**Changes to the data.** Every log was reduced to times, token counts, prefix lengths, model names and event marks. Text, names
and paths were removed, and identifiers were replaced by sequence numbers. The v0.1 features keep the source's own hashed
session names. Exact revisions are in `datasets/revisions.json`. The sources' authors do not endorse this study.

Sources, revisions and license statements were last checked on 2026-12-26.

The Apache-2.0 text is in [LICENSE-APACHE-2.0](LICENSE-APACHE-2.0). Prices are facts from the pages listed in
[references/pricing.md](references/pricing.md). Python packages used by the scripts are listed in `requirements.txt` and are
not redistributed.
