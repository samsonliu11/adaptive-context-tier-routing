# Abstract

A router that keeps a long agent session on the widest context window it has used protects the session from being cut off, but may pay for a wide model long after the session needs one. This study asks whether a cost-aware rule for letting go does better. It compares thirteen policies on twenty synthetic scenarios and on public agent traces (67,655 held-out requests), under a plan frozen before the held-out runs. The outcome is inference cost plus an assumed loss *K* for each *forced compaction*: a tool loop that outgrows its model and is refused.

**Holding a tier is insurance, and on real traces it is usually overpriced.** At *K* = $0.50, routing every request afresh has the lowest objective in all three trace pools. Holding the widest served tier, as pull request #9261 does, costs 8% to 40% more. It breaks even only when a forced compaction costs about $5 (Claude Haiku 4.5 and Sonnet 5.6), $45 (GPT-5.4 mini and GPT-5.4) or $3 (a made-up pool of four windows from 32K to 1M).

**If the insurance is wanted, pricing it is cheaper than holding.** Adding one term to the router's existing session policy, the chance that the coming tool loop outgrows a model's window times its loss, gives the same protection as the widest tier for less in the made-up pool: 29% less on synthetic sessions, 18% less on the traces. With the Claude models it costs the same, and with the GPT models it never holds as much. The term needs no new session state.

**A more elaborate policy was not worth it.** The planned proposal, a regret-bounded release rule with a proven worst-case factor, met its cost and safety criteria but did not beat the one-term version. On the example session that motivated the work, neither saves anything.

The recommendation is to leave every default alone and to record the overflow chance in the session policy's trace first. *K*, equal answer quality and the refusal model are assumptions, and the benefit of a stable window to a client that plans around it is not measured.

The full report is in [report/report.md](report/report.md).
