# Status

Work in progress, 2026-12-25. Nothing after `v0.1.0` has produced a result yet.

## Done

- Original study committed unchanged and tagged `v0.1.0`; it now lives in `studies/v0.1/`, where its own `SHA256SUMS` still verifies. A read-only copy is in `../adaptive-context-tier-routing-original-backup/`.
- Upstream read at `56168028e7a9b2c8123d0847b862d2cf24d79b65`; PR #9261 at `79a3191b4`, PR #8577 merged.
- Parsers and resumable fetchers for three new sources, at the revisions in `datasets/revisions.json`. They keep numbers only.
- Fork worktree `../semantic-router-overflow-risk`, branch `research/overflow-risk`, at that upstream commit, without changes.

## New data

| Source | License | Use |
| --- | --- | --- |
| `cfahlgren1/SWE-chat` | ODC-BY | real multi-instruction sessions: train, development, validation, held-out, split by repository |
| ten `pi` session sets | MIT, Apache-2.0 | another harness, out of distribution |
| `risenlab/agentlogs`, ten parts, usage columns | CC-BY-4.0 | cloud agents, one long loop each, out of distribution |

The 67,655 requests of v0.1 are a historical set, no longer unseen. Known limits: Claude Code logs understate output tokens; clients compact at their own model's window.

## Next

1. Finish the fetches (`fetch.py swechat`, `fetch_agentlogs.py`; both skip what they have), then combine, hash and split by repository before looking at any policy result.
2. Port `studies/v0.1/sim` into `simulator/`, `algorithms/`, `src/actr/`.
3. Overflow predictors: global curve, session-shrunk, feature-based, conformal, change-point; Brier, calibration error. Compare with perfect foresight to bound what prediction can be worth.
4. Measure what real compactions cost (tokens re-read, summary, time) and keep that apart from the assumed penalty; sweep the penalty from $0 to $100.
5. Policies A to N; freeze a plan before the held-out run; at least 100,000 synthetic sessions.
6. Router: `Step` has no window and `Terms` no overflow term in `pkg/sessionpolicy/policy.go`; `decideSessionPolicy` in `pkg/extproc/session_policy_decision.go` builds the steps. Add `overflow_risk` with modes off (default), shadow (trace only) and apply. Test on main, main with #9261, main with shadow, and all combined on local branches.
7. Performance, reports in three languages, audit, checksums, ZIP.
