# Contributing

Corrections matter most: a wrong number, an unfair baseline, a missing source.

- **Do not change recorded results.** `studies/v0.1/`, `evidence/` and the held-out files in `results/` are a record. A
  correction goes next to them, with a note in `CHANGELOG.md`.
- **Decide first, then look.** A new policy needs its own plan and hashes before it meets a split nothing has read. Every
  existing split has now been read, so a confirmation needs new sessions.
- **No private data.** Only numeric features may be committed. Raw logs stay in `datasets/raw/`, which git ignores.
- **Tests stay strict.** Fix the cause, not the assertion. Keep each failing fuzz input in `tests/testdata/`.
- **No number by hand.** Reports are filled from `report/numbers.json`, which `scripts/cite_numbers.py` writes with the source
  of every value. Change all three languages together; `scripts/report.py` stops if they disagree.

Before a change is done:

```
scripts/verify.sh
```

`README.md` is filled from `report/src/readme.template.md`. Edit the template.
