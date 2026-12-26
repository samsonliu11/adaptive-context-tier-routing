# Analysis plan, frozen before the held-out evaluation

Written 2026-12-26, before any forecast or policy was run on a held-out split.
`evidence/freeze-0.4.sha256` holds the hashes of this file and of everything
that decides a result. No third party has timestamped it.

## What had been seen

- Every policy and forecast on train and dev (tuning) and on validation
  (choice of the primary policy).
- Counts, sizes and dates of every split; they were used to draw the splits.
- Recorded compactions on train, dev and pi (`results/compaction_development.json`).
  pi is therefore unseen for policies and forecasts only.
- v0.1 published results on synthetic seeds 2000–2029 and on its own trace. This
  plan uses seeds 3000–3041 and none of that trace.

## Data

| Cell | Clusters | Use |
| --- | --- | --- |
| test | 30 repository groups, 750 sessions, 83,911 requests | confirmatory |
| test-early, test-later | repositories split by date | transfer in time |
| pi, agentlogs | other harnesses | transfer across harnesses |
| synthetic | 24 scenarios × 42 seeds × 100 sessions = 100,800 | controlled cases, risk fitted on seeds 1000–1019 |
| synthetic-transfer | the same scenarios, 20 sessions a seed | risk fitted on real sessions |

Client compactions inside a tool loop are undone (`-restore`), because the
client made them at its own model's window. Loops stay on their first model.
A request that the bound model cannot hold is refused, and the client compacts
it as recorded clients do (`data/client.json`).

## Outcomes

- Inference cost in USD at list prices, summaries included.
- Refusals: requests a chosen or bound model cannot hold while another could.
- J = cost + K × refusals. Token costs of the compaction are already in the
  cost, so K holds only what the bill does not show. $0.17 is the measured mean
  wait inside a loop priced at upstream's $0.002 per second. $0.50 is v0.1's
  assumption. $2 and $10 are operator preferences, not measurements.

## Confirmatory family

Three pools (R-anthropic-tok30, R-openai-maxin, S-mono), test split. Two-sided
sign-flip tests on repository totals (20,000 flips), Holm over the family; 95%
percentile bootstrap intervals over repositories (10,000).

- **P1** M-hybrid against A-stateless on J, K = 0.17, 0.5, 2, 10.
- **P2** M-hybrid against J-utility+risk at K = 2, 10: does pricing the whole
  loop earn its complexity?
- **P3** M-hybrid against I-utility, K = 0.17 to 10: what the overflow
  information adds to upstream's utility.
- **P4** The logistic forecast has a lower Brier score than the growth curve on
  test, test-early, test-later, pi and agentlogs; it counts as shown where the
  95% interval lies below zero.

M-hybrid is primary because it had the best mean J ratio over K = 0.5, 2, 10 on
validation (0.9590); K-confident was next (0.9595), a difference that means
nothing. x-release had the best score on tuning data and 0.9794 on validation.

## Decision rule

- Recommend turning the term on for a pool only if P1 favours M there with an
  interval below zero at a K that an operator can justify by measurement.
- If P4 holds but P1 does not, recommend shadow mode only.
- If P2 does not favour M, the single added term J is the form to propose.

## Expected from validation

- No gain over stateless routing at $0.17 or $0.50; a small loss on S-mono.
- Break-even near $7.50 for the Claude pool, above $20 for the GPT pool, near
  $0.85 for S-mono, with wide intervals.
- Every policy identical on R-anthropic-now, where both models have one window.
- Perfect foresight of one loop gains little over the forecast, and foresight
  with the added term (J*) is worse than stateless routing at small K.

## Secondary, without correction

All other policies, pools and scenarios; break-even K on 14 values from 0 to
100; ablations of M; output reserves of 0, 8K, 64K and 128K; no loop lock;
compactions as recorded; exact cache knowledge; kept histories; v0.1's client;
regret against the offline optimum with kept histories, K charged for every
refusal; adversarial demand; calibration; time and memory.
