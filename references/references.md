# References

Entries 1–18 were checked on 2026-12-25 for v0.1, the others on 2026-12-26, each against arXiv, Crossref, the ACL Anthology
or the NeurIPS proceedings. The search was not systematic, so this list cannot support a claim that something is new.

## Online algorithms

1. A. R. Karlin, M. S. Manasse, L. Rudolph, D. D. Sleator. Competitive snoopy caching. *Algorithmica* 3, 79–119, 1988. [doi:10.1007/BF01762111](https://doi.org/10.1007/BF01762111)
2. M. Purohit, Z. Svitkina, R. Kumar. Improving Online Algorithms via ML Predictions. *NeurIPS* 2018. [abstract](https://proceedings.neurips.cc/paper_files/paper/2018/hash/73a427badebe0e32caa2e1fc7530b7f3-Abstract.html)
3. A. Wei, F. Zhang. Optimal Robustness-Consistency Trade-offs for Learning-Augmented Online Algorithms. [arXiv:2010.11443](https://arxiv.org/abs/2010.11443), 2020.
4. A. Antoniadis, C. Coester, M. Elias, A. Polak, B. Simon. Online metric algorithms with untrusted predictions. [arXiv:2003.02144](https://arxiv.org/abs/2003.02144), 2020.

## Routing over several turns

5. S. Miao, T. Nie, Y. Zhou, S. Yuan, Y. Lu, Y. Zhu. Routing and Cache Retention for Multi-Turn LLM Inference: Theory and Implementation. [arXiv:2611.34584](https://arxiv.org/abs/2611.34584), 2026.
6. J. Zhang et al. From Myopic Selection to Long-Horizon Awareness: Sequential LLM Routing for Multi-Turn Dialogue. [arXiv:2604.12385](https://arxiv.org/abs/2604.12385), 2026.
7. Y. Zhang et al. MTRouter: Cost-Aware Multi-Turn LLM Routing with History-Model Joint Embeddings. [arXiv:2604.23530](https://arxiv.org/abs/2604.23530), 2026.
8. S. Agarwal et al. Switchcraft: AI Model Router for Agentic Tool Calling. [arXiv:2605.07112](https://arxiv.org/abs/2605.07112), 2026.
9. J. Xue, M. Zheng, H. Huang, Q. Lou. MultiTurnRoute: A Platform for Building and Evaluating Multi-Turn LLM Routers. [arXiv:2611.10848](https://arxiv.org/abs/2611.10848), 2026.
10. M. Wang, J. Zuo, Z. Dai, Z. Wang, F. Kong. MARS: Memory-Aware Routing for Session-Level LLM Assistants. [arXiv:2610.23583](https://arxiv.org/abs/2610.23583), 2026.
11. Y. Wang et al. SWRouter: Similarity-Contractive Window Routing for Multi-Turn Large Language Model Conversations. [arXiv:2609.11414](https://arxiv.org/abs/2609.11414), 2026.
12. LiteLLM. Auto-Router: Route on Context Size and Modality. 2026. <https://docs.litellm.ai/blog/auto-router-more-routing-configurations>

## Agent workloads, caches and context

13. B. Liu et al. Agentic Coding in the Wild: Characterizing GitHub Copilot Traces at Production Scale. [arXiv:2608.00101](https://arxiv.org/abs/2608.00101), 2026.
14. M. Arya et al. Understanding KV Residency in Production-Scale Agentic LLM Workloads. [arXiv:2610.22863](https://arxiv.org/abs/2610.22863), 2026.
15. P. Kumar, R. K. Pandey. TurnCost: Turns, Not Observations: Cache-Aware Loop Engineering for Coding Agents. [arXiv:2610.15093](https://arxiv.org/abs/2610.15093), 2026.
16. M. Busch, M. Tacke, R. C. Aydin, C. Feiler, C. J. Cyron. CTXAgent: Self-Controlled Context Management of LLM Agents. [arXiv:2610.34425](https://arxiv.org/abs/2610.34425), 2026.

## Data and prior work of the author

17. SemiAnalysis. `cc-traces-weka-with-subagents-060526`, revision `8a5df339ba3c31a48dd79a2f5ceb81e08679266b`, Apache-2.0. <https://huggingface.co/datasets/semianalysisai/cc-traces-weka-with-subagents-060526>. Used by v0.1 only.
18. S. Liu. Jev-BAH: Budget-Aware Hybrid Retrieval for Cost-Efficient Agent Skill Selection. Version 1.0.0rc5, 2026. <https://github.com/samsonliu11/Jev-BAH>

## Added for this version

19. S. Weinberger, A. Hozez. Token Reduction Is Not Cost Reduction. [arXiv:2607.12161](https://arxiv.org/abs/2607.12161), 2026.
20. B. Cao et al. Glass-Box Your Compaction: Explaining and Controlling Agent Working Memory with Graph Edits. [arXiv:2612.37982](https://arxiv.org/abs/2612.37982), 2026.
21. C. Sun et al. Hinge: Learning Efficient Long-Horizon Software Agents from Compaction Boundaries. [arXiv:2612.23859](https://arxiv.org/abs/2612.23859), 2026.
22. J. Wang, Y.-Y. Qian, K. Xue, C. Qian, P. Zhao, Z.-H. Zhou. Robust Length Prediction: A Perspective from Heavy-Tailed Prompt-Conditioned Distributions. [arXiv:2604.07931](https://arxiv.org/abs/2604.07931), 2026.
23. J. Xue, Q. Lou, J. Xing, H. Huang. R2-Router: A New Paradigm for LLM Routing with Reasoning. [arXiv:2602.02823](https://arxiv.org/abs/2602.02823), 2026.
24. H. Zheng et al. Scheduling LLM Inference with Uncertainty-Aware Output Length Predictions. [arXiv:2604.00499](https://arxiv.org/abs/2604.00499), 2026.
25. Y. Shi, J. Li, Y. Liu. CARTA: Coordinating Session Admission, Context Compaction, and Cache Eviction for Memory-Constrained LLM Agent Serving. [arXiv:2612.14381](https://arxiv.org/abs/2612.14381), 2026.
26. M. Z. Pan, S. Yang, N. Arabzadeh, W.-L. Chiang, I. Stoica, M. Zaharia. HarnessTax: How Much Does the Harness Matter for Coding Agents? [arXiv:2612.05657](https://arxiv.org/abs/2612.05657), 2026.
27. Y. Fu, H. Zhong, D. Huang, Y. Lu. FLARE: Fine-Grained Length-Aware Routing for Resource-Efficient Heterogeneous LLM Serving. *ACL* 2026, 22249–22266. [doi:10.18653/v1/2026.acl-long.1018](https://doi.org/10.18653/v1/2026.acl-long.1018)
28. Z. Liu, Y. Zheng, F. Kong, Z. Zhao. QUARTZ: Quantile-Aware Routing and Queueing for TTFT SLOs in LLM Serving. *Findings of ACL* 2026, 37886–37896. [doi:10.18653/v1/2026.findings-acl.1888](https://doi.org/10.18653/v1/2026.findings-acl.1888)
29. J. Baumann, V. Padmakumar, X. Li, J. Yang, D. Yang, S. Koyejo. SWE-chat: Coding Agent Interactions From Real Users in the Wild. [arXiv:2604.20779](https://arxiv.org/abs/2604.20779), 2026. The paper of the main dataset; [datasets/README.md](../datasets/README.md) lists every source and license.

Prices are in [pricing.md](pricing.md), upstream issues and commits in [upstream.md](upstream.md).
