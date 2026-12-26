# Draft comment for #8533

Status: draft, not posted. It follows the author's comment of 2026-12-25 and needs a public link to the repository first.

---

Results of the overflow-risk study I mentioned above. In short: worth recording, not worth routing on yet.

I replayed 757,431 recorded requests from 15,000 public agent sessions, with splits by repository and date and a plan frozen before the held-out runs. Costs are simulated from list prices.

- **Cost of a refusal:** in recorded compactions inside a tool loop, the mean wait is 86 s, about $0.17 at the policy's $0.002 per second. The compaction's tokens are already on the bill, and later requests get cheaper.
- **Forecast:** a small logistic model predicts whether a loop will outgrow a window better than a fixed growth curve on all five held-out sets.
- **Routing:** at $0.17, no policy I tried was measurably cheaper than stateless routing at list prices. Break-even is $5.03 per refusal for Haiku 4.5 / Sonnet 5.6 and $24.59 for GPT-5.4 mini / GPT-5.4.
- **Not measured:** what a refusal does to the task itself. If that is worth dollars rather than cents, the answer changes.

I have a tested patch that adds the chance per step to the `session_policy` trace. It is off by default, needs no new session state, and leaves responses, backend calls and stored memory unchanged in shadow mode.

Would a shadow-only version be useful here? If so I would open it as a small PR, and leave the token estimates to #9894.
