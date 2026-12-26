# Status, 2026-12-26

No pushes, no public repository, no upstream PR, no GitHub comments. Local commits and tags only, without AI co-author lines.

## Done

- v0.1.0 to v0.3.0: original study, forecasts, algorithm comparison.
- v0.4.0: held-out evaluation and a follow-up on an unread split (`results/heldout`, `results/followup`).
- Router option `overflow_risk` (disabled, shadow, apply) on branch `research/overflow-risk` in `../semantic-router-overflow-risk`, based on upstream `16d403f32`.

## Next

1. v0.5.0 and v0.6.0: copy patches, test logs and notes from the router branch to `integration/`.
2. v0.7.0: measure overhead, throughput and memory again when the machine is quiet.
3. v0.8.0: write up robustness, ablation, failure cases.
4. v0.9.0: README, licenses, references, upstream audit, figures, reports in English, Simplified and Traditional Chinese.
5. v1.0.0: audit of every number, SHA256SUMS, ZIP, integration proposal, comment draft (not posted).

## Continue

    go test ./...                                   # simulator and policies
    shasum -a 256 -c evidence/freeze-followup.sha256
    scripts/evaluate.sh test "test-early,test-later" 3000 42 build/heldout   # about 8 minutes
    python experiments/analyze.py build/heldout results/heldout              # about 6 minutes
