# Status, 2026-12-26

Version 1.0.0 is complete. Nothing has been pushed, published or posted. All commits and tags are local.

## Where things are

- Report: `report/`. Router option: `integration/`. Versions: `CHANGELOG.md`.
- The router commits are on branch `research/overflow-risk` in `../semantic-router-overflow-risk`, three signed-off commits on
  upstream `16d403f32`. `integration/patches/` holds the same commits.
- Archive: `../adaptive-context-tier-routing-v1.0.0.zip`. The archive without a version in its name is the original v0.1.

## Needs the author's decision

1. Whether to publish this repository. The comment draft needs a public link.
2. Whether to post `integration/comment-draft-8533.md` on #8533.
3. Whether to propose the router patches upstream. The proposal asks for shadow mode only.

## Open questions for later work

- What a refused loop does to the task itself. Every break-even value in the report depends on it.
- Every split has now been read. A new policy needs new sessions for its confirmation.
- The PDFs' figure labels are in English in all three editions.

## Check

    PYTHON=.venv/bin/python scripts/verify.sh
