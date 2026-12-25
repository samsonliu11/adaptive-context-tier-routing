# Analysis plan, frozen before the held-out evaluation

Written 2026-12-25, after design and tuning on the development split and before
any policy was run on the evaluation split. `evidence/freeze.sha256` holds the
hashes of this file, the simulator, the tuned parameters, the priors and the
analysis code at that moment. No third party has timestamped it.

## What had been seen

- Every policy on the development split: synthetic seeds 1000–1009 and the 30%
  of trace sessions that `devSession` selects. Policy designs, defaults and
  `data/tuned.json` come from there. Two designs were dropped on that evidence:
  a proposal that reserved a fixed quantile of loop growth, and one whose client
  retried a compacted request on the model that had refused it.
- Descriptive statistics of the whole trace, evaluation sessions included:
  prompt and output percentiles, session lengths, pauses, and how often a
  session's demand falls below a window it had crossed. No policy result on an
  evaluation session.

## Data

- Synthetic: 20 scenarios, seeds 2000–2029, 20 sessions each. The unit of
  resampling is the seed. "Synthetic S-mono" pools the 18 scenarios that run on
  that pool.
- Trace: the 70% of sessions not used for development, under three primary
  pools (S-mono, R-anthropic, R-openai) and three secondary ones. The unit of
  resampling is the trace session with its subagents.
- Primary regime: a tool loop stays on the model that started it.

## Outcomes

- Cost: simulated inference USD.
- Forced compactions per 1,000 requests: requests a bound or misjudged model
  refuses while another eligible candidate would have held them.
- J = cost + K × forced compactions, K = $0.50 unless stated. K is an assumed
  preference, not a measurement. It is swept over 0–5.

## Primary comparisons

Four cells each: synthetic S-mono, and the trace under S-mono, R-anthropic and
R-openai. Two-sided sign-flip permutation tests on paired cluster differences
(20,000 flips), Holm-corrected over the 16 tests of P1, P3, P4 and P5; 95%
percentile bootstrap intervals (10,000 resamples of clusters).

- **P1** Proposal I costs less than widest-served A.
- **P2** I forces at most 1 more compaction per 1,000 requests than A (upper end
  of the 95% interval below +1).
- **P3** The overflow-risk term lowers forced compactions: W against V.
- **P4** I against W on J: whether I's accounts and forecasts earn their
  complexity over one added term.
- **P5** I against the stateless policy on J.

## Decision rule

I is worth proposing only if P1 and P2 hold on the synthetic cell and at least
two trace cells, and P4 favours it. If P1–P3 hold and P4 does not, the smaller
change W is the one to propose. If P5 favours the stateless policy, the report
says so in the abstract and gives the K above which that reverses.

## Expected failures

- No saving where the wide model is the cheapest (S-widecheap, R-mixed).
- No effect of W or I on the trace under R-openai, whose narrow window of 400K
  is rarely outgrown.
- On the development trace the stateless policy had the lowest J at K = 0.5.

## Secondary, reported without correction

Every other policy, pool and scenario; the frontier over each policy's own
risk setting; no tool-loop lock; ablations of I; exact cache knowledge; pause
and reserve settings; swapped and missing priors; regret against the offline
oracle; the adversary; calibration; overhead, memory and throughput.
