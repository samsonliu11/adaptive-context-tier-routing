# Datasets

Numeric features of three public collections of coding-agent logs, one row per model request. No prompt, answer, tool
output, name or path is stored. The features keep their sources' licenses; [LICENSES.md](../LICENSES.md) has the notices.

| Set | Source | License | Role |
| --- | --- | --- | --- |
| `swechat` | [`cfahlgren1/SWE-chat`](https://huggingface.co/datasets/cfahlgren1/SWE-chat), a copy of `SALT-NLP/SWE-chat` ([paper](https://arxiv.org/abs/2604.20779)) | ODC-BY | train, dev, validation, test |
| `pi` | eight `thomasmustier/*-sessions` sets, `moikapy/0xKobolds` | MIT | out of distribution: another agent, other models |
| `pi` | `dacorvo/transformers-coding-session-pi-traces` | Apache-2.0 | same |
| `agentlogs` | [`risenlab/agentlogs`](https://huggingface.co/datasets/risenlab/agentlogs), ten evenly spaced parts of 505 | CC-BY-4.0 | out of distribution: cloud agents, one instruction each |

Revisions are pinned in `revisions.json`. `manifest.json` holds every count below, per split, with the files' hashes.

## Totals

| | SWE-chat | pi | AgentLogs |
| --- | ---: | ---: | ---: |
| Logs fetched | 5,143 | 875 | 9,104 |
| Repositories | 186 | 10 | 4,815 |
| Sessions kept | 5,087 | 809 | 9,104 |
| Requests kept | 377,055 | 78,994 | 301,382 |
| Input tokens, cached ones included | 47.8 billion | 7.7 billion | 23.6 billion |
| Output tokens, as recorded | 115.7 million | 31.7 million | 111.4 million |
| Output tokens, repaired | 196.6 million | exact | exact |
| User instructions | 35,275 | 5,295 | 9,104 |
| Compactions, automatic / manual | 991 / 75 | 413 / not marked | not recorded |
| Context-overflow errors | 34 | 25 | not recorded |
| Failed tool results | 16,899 of 422,466 | 4,454 of 82,701 | not recorded |
| Left out: requests copied from another session | 5,723 | 1,994 | none found |
| Left out: logs without a request, or only copies | 56 | 66 | not counted |
| Left out: answers that report no usage | 3,382 | 901 | not counted |
| Left out: training requests after the cutoff | 170 | – | – |

## Checks

- Every SWE-chat and pi log was read twice. Size and hash match what the hub states, both readings agree, and no line failed
  to parse.
- AgentLogs is read by column ranges, so whole-file hashes cannot be checked. The first and last session of each part may
  continue in another part and are left out.
- SWE-chat holds 5,850 transcripts. The copy used here leaves out 707 in formats its viewer cannot show (OpenCode, Gemini
  CLI and others).

## Limits of the records

- **Output tokens.** Claude Code often logs the count of a stream's first chunk. `tokens_out` raises it to the prompt growth
  that the log's text does not explain. On pi, where counts are exact, the same repair finds 96% of all output tokens and is
  within 25% on 70% of requests. `out_recorded` keeps the logged value.
- **Compaction.** The agents compact at their own model's limit, so prompts above about 167K tokens are rare in Claude Code
  sessions. The data shows what agents did under those limits, not what they would have needed.
- **Shared prefixes** are inferred: a prompt extends the last one unless it shrank, followed a compaction, or read less than
  half of it from a cache that should still be warm.
- **Tool results** over 10 KB are cut in the SWE-chat copy. Token counts are not affected.

## Privacy

- **Stored per request:** seconds since the session began, the date, token and character counts, cache reads and writes, prefix
  length, counts of tool results, marks for instructions and compactions, and the model's name.
- **Not stored:** any text, and any name of a person, repository, file or tool. Logs are reduced in memory while they are read.
- **Pseudonymous, not anonymous.** Sequence numbers replace the sources' identifiers, and the mapping is not published. But the
  counts are unchanged, so whoever holds a public source can match its sessions to rows here. The rows reveal nothing that the
  source does not. Please do not use them to identify people.
- **Removal.** The authors of SWE-chat accept
  [removal requests](https://huggingface.co/datasets/SALT-NLP/SWE-chat#data-removal-requests). For rows in this repository, open an
  issue here.

The original SWE-chat page asks visitors to share their account details before a download. The copy used here is public, states
that its files are unchanged, and carries the same license.

## Splits

Repositories that share an owner or a developer form one group, and a group is in one split only. Train and dev end before
2026-03-11; validation and test begin on it.

| Split | Groups | Sessions | Requests | Shares with training |
| --- | ---: | ---: | ---: | --- |
| train | 38 | 1,459 | 106,708 | |
| dev | 18 | 331 | 19,260 | period |
| validation | 23 | 343 | 33,895 | nothing |
| **test** | 30 | 750 | 83,911 | nothing |
| test-early | 36 | 783 | 45,917 | period |
| test-later | 37 | 984 | 58,663 | repositories |
| unused | 27 | 437 | 28,701 | |

The rule was picked among 464 on group counts, set sizes and dates alone, before any policy ran.

## Rebuild

```
export SSL_CERT_FILE=/etc/ssl/cert.pem   # macOS python.org builds only
python3 datasets/fetch.py pi && python3 datasets/fetch.py swechat
python3 datasets/fetch_sessions.py && python3 datasets/fetch_agentlogs.py   # need pyarrow
python3 datasets/build.py write
```
