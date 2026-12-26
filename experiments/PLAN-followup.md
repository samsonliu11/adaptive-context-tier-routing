# Follow-up plan for O-netloss, frozen before its confirmation run

Written 2026-12-26, after the held-out results in `results/heldout/` were seen.

## Why

On test, M and J cost up to 15% more than stateless routing at K = $2 on the
Claude pool and up to 31% more at K = $10 on the GPT pool. Both charge a refusal
in full and leave out that the compacted history is cheaper to send afterwards.
Post-hoc variants of M that count later requests (`results/heldout/posthoc.csv`)
lost that harm and kept the gains. They were picked after seeing the test split,
so that split cannot confirm them.

## Policy

O-netloss is J-utility+risk with one change. The loss of a refusal on model m is

    max(0, K - n * (price of a request just beyond m's window - price of one after a compaction))

each on the cheapest model that holds it. n = 70 is the median number of
requests that followed a compaction inside a loop on the train split
(`results/compaction_train.json`). It is not tuned. The form was compared with J
and M on train, dev and validation only (`results/followup/development_rows.csv`, 49 cells:
worst ratio to stateless 1.024 against J's 1.086, mean 0.748 against 0.755).

## Confirmation data

- The `unused` split of SWE-chat: 27 repository groups, 437 sessions, 28,701
  requests. No forecast or policy has been run on it.
- Synthetic seeds 4000–4041, 20 sessions each on 24 scenarios.

Test, test-early, test-later, pi and agentlogs are reported too, as post-hoc.

## Tests

J = cost + K × refusals; bootstrap intervals over clusters as in `PLAN.md`; sign-flip
tests, Holm over F1 and F2.

- **F1** O against J at K = 2 on the Claude pool and K = 10 on the GPT pool: lower.
- **F2** O against J at K = 10 on the Claude pool and at K = 2 and 10 on S-mono:
  the upper end of the interval is below +5%.
- **F3** O against stateless routing at K = 0.17, 0.5, 1, 2, 5, 10 on the Claude
  and GPT pools: the point estimate is at most +2% everywhere.

If F3 fails, O is reported as a rejected repair.
