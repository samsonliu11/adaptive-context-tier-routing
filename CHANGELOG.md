# Changelog

Versions 0.1.0 to 0.9.0 were local milestones. They were first published together with 1.0.0.

## Unreleased

- Pull request #9261 has fixed the fault that the integration tests met. The README and the integration notes now name the tested commit and the fix. No result changes.

## 1.0.0 - 2026-12-26

First public release.

- Final audit, recorded in `evidence/publication-audit.md`: datasets, results, printed tables, reports, citations, history and archive.
- `scripts/audit.py` recomputes every published J on the recorded sets, the break-even brackets, one interval and the dataset totals from the raw rows, with code of its own. `scripts/audit_tables.py` does the same for the values printed in the report's tables.
- The title of the study is now that of the research project. The README is filled from the same numbers as the reports.
- The reports say what shadow validation does not show, name the limits of the $0.17 and of the timings, and give the full upstream commit.
- Licenses: the features are offered under their sources' licenses, with the notice that ODC-BY asks for. The dataset notes explain why the features are pseudonymous and not anonymous.
- Corrected the title of reference 12.
- Removed the comment draft. It was a working note.
- `SHA256SUMS` over every file, and an archive checked after extraction.

Result in one line: the overflow risk can be forecast, but at the measured cost of a refusal, $0.17, routing on it does not pay at list prices. The router option is meant for shadow mode only.

## 0.9.0 - 2026-12-26

- Report in English, Simplified Chinese and Traditional Chinese, as Markdown and PDF. All three are filled from `report/numbers.json`; the build stops if they cite different numbers, tables, figures or sources.
- The report now gives every planned test, including those that failed, and the four waits left out of the $0.17 estimate.
- README, licenses, citation, reproduction guide, results guide, `scripts/verify.sh`, `scripts/package.sh`.
- Integration proposal and comment draft. Neither is posted.

## 0.8.0 - 2026-12-26

- New tests: window boundary, order of candidates, long sessions with a restart, missing forecast, and fuzzing of every policy's choice.
- Fixed: M-hybrid returned no model when offered one that the prompt already exceeded. Fuzzing found it. The simulator never offers such a model, so no recorded result changes.
- Fixed: the ninth digit of a sum depended on the order in which workers finished.
- A full rerun reproduces all 29 result files. The tables rebuilt from the recorded rows are identical.
- Adversarial demand again, with O-netloss: up to 4.00 times the offline optimum.
- Correction to 0.4.0: O-netloss is not harmless everywhere. On the made-up pool S-mono at $0.17 it costs up to 4.3% more than stateless routing on five of six recorded sets. At list prices it stays within 0.1% on the confirmation split.
- `scripts/posthoc.sh` now makes `results/heldout/posthoc.csv`, which had come from an unsaved script. The file is the same.

## 0.7.0 - 2026-12-26

- Time per decision, throughput and memory for nine policies, O-netloss included; the router's own decision step with the option off, in shadow and applied (6.2, 9.5 and 9.6 µs).
- State is 256 bytes per session, whatever the session's length. Decisions allocate nothing in the simulator.
- Times come from a laptop with other work running.

## 0.6.0 - 2026-12-26

- Apply mode, tested only: a long instruction moves to the wide model and its loop completes; on the narrow model it ends in 400. It routes only where the session policy itself is set to apply.
- Tested together with pull request #9261. That head answers 500 to some workflow and Fusion requests with the option on or off; with its separate fix all pass.
- Recommendation: do not use apply at the measured loss.

## 0.5.0 - 2026-12-26

- Router option `overflow_risk` with a shadow mode, as patches on semantic-router `16d403f32`. It records the chance, its price and the choice it would lead to.
- In 24 of 24 combinations of adapter, API, streaming and backend format, shadow mode changes no status, header, body, backend call or stored memory.
- The full `pkg/extproc` suite has the same two failures as unmodified `main` on this machine, and five more tests, which pass.

## 0.4.0 - 2026-12-26

- Held-out evaluation under a plan and hashes frozen first: three test splits, two other datasets, 100,800 synthetic sessions.
- The forecast beats the plain growth curve on all five held-out sets.
- The routing gain does not appear at the measured loss of about $0.17 per refusal: M equals the stateless baseline on both main pools. At $2 it is 13.6% worse on the Claude pool; at $10 it is 22.3% better.
- M shows no significant gain over the one-term policy J.
- Follow-up policy O-netloss, confirmed on a split nothing had read: it does no harm, but does not beat J.
- `evidence/changes_after_freeze.md` lists what changed after each freeze.

## 0.3.0 - 2026-12-26

- Policies A to M, two perfect-foresight bounds and the offline optimum N in one engine; `experiments/tune.py` tunes them by one criterion.
- M-hybrid prices the whole coming loop, a compaction inside it included.
- Four new synthetic workloads: retrieval, reasoning, bursts, marathon.
- Comparison on the validation split in `results/validation/`.
- Fixed: the offline optimum could not open on a model that a wrong prompt estimate admits, so on `13-bad-estimates` some policies beat it. v0.1's optimum has the same flaw; its sources and results stay as they were.

## 0.2.0 - 2026-12-26

- Three datasets of recorded agent sessions as numeric features, with frozen splits by repository and date.
- Cost of 902 recorded compactions, `experiments/compaction_cost.py`.
- Twelve forecasts of a loop outgrowing its window, `experiments/predictors.py`; a logistic forecast on eight inputs is used from here on.
- The v0.1 simulator split into packages; twelve policies reproduce v0.1's decisions exactly.

## 0.1.0 - 2026-12-25

- Original simulation study, unchanged in `studies/v0.1/`.
