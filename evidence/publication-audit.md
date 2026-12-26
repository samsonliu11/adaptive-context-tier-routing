# Publication audit, 2026-12-26

Done before version 1.0.0 was published, by the author with the help of an AI assistant. No third party has repeated it.

## Data

| Check | Result |
| --- | --- |
| Recount of all feature files with separate code | 757,431 requests, 15,000 sessions, 79,148,098,035 input tokens; as in `datasets/manifest.json` |
| Features, events and manifest rebuilt from the parsed rows | identical, byte for byte |
| 130 random SWE-chat and pi logs under 3 MB, downloaded again at the pinned revisions and read with a separate parser | same hashes; all 8,559 requests agree |
| One of the ten AgentLogs parts, read again from its source | all 37,982 requests agree |
| License statements of the fourteen source datasets | as in [LICENSES.md](../LICENSES.md) |

The other logs were not downloaded a third time. They had been read twice when the dataset was built.

## Results

| Check | Result |
| --- | --- |
| Full rerun of the evaluation from a fresh clone | 29 of 29 row files agree: counts equal, amounts equal to the ninth digit |
| Analysis of the rerun | all recorded lines identical, except one unprinted interval bound that differs by one unit in its sixth digit |
| Compaction costs, follow-up, post-hoc and adversary tables | identical |
| `scripts/audit.py` | 4,176 published comparisons agree; no hard constraint broken |
| `scripts/audit_tables.py` | 599 values printed in Tables 4 to 13 agree |

Times and throughput were not measured again. They depend on the machine and on what else runs.

## Reports

- The three editions have the same tables, figures, formulas, citations and numbers. All 1,014 numbers in their tables appear in each PDF.
- Titles, first authors and years of the cited papers agree with arXiv, Crossref and the NeurIPS proceedings. One web page had
  a wrong title in the reference list. It is corrected.

## History

- Every tag is annotated. Every tagged version builds and passes its tests, and contains the original v0.1 files unchanged.
- Every commit and tag has the author's name and GitHub no-reply address.
- Every object in the history, compressed files and PDFs included, was searched for home directories, email addresses, keys,
  tokens, session links and private host names. Only the no-reply address was found.
- The history contains earlier working notes: old versions of `STATUS.md` and a comment draft that was never posted.

## Not covered

- Whether the sources' own statements about consent and licensing are right.
- The upstream test suites. Their results come from the recorded logs in `integration/logs/`.
