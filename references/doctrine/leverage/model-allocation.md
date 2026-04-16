# OpenAI Model Comparison: GPT-5 Family

This skill should allocate model work by quantitative leverage metrics, not status language.

| Feature | [GPT-5.4](https://developers.openai.com/api/docs/models/compare) | [GPT-5.3-Codex-Spark](https://developers.openai.com/api/docs/models/compare) | [GPT-5.4 mini](https://developers.openai.com/api/docs/models/compare) | [GPT-5.4 nano](https://developers.openai.com/api/docs/models/compare) | [GPT-5 nano](https://developers.openai.com/api/docs/models/compare) | [GPT-5 mini](https://developers.openai.com/api/docs/models/compare) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Description** | Best intelligence at scale for agentic, coding, and professional workflows. | Real-time coding model optimized for ultra-low latency; first Cerebras-powered release. | Strongest mini model yet for coding, computer use, and subagents. | Cheapest GPT-5.4-class model for simple high-volume tasks. | Fastest, most cost-efficient version of GPT-5. | Near-frontier intelligence for cost-sensitive workloads. |
| **Reasoning** | ● ● ● ● ● | ● ● ● ○ ○ | ● ● ● ● ○ | ● ● ● ○ ○ | ● ● ○ ○ ○ | ● ● ● ● ○ |
| **Speed** | ⚡ ⚡ ⚡ | ⚡ ⚡ ⚡ ⚡ ⚡ | ⚡ ⚡ ⚡ ⚡ | ⚡ ⚡ ⚡ ⚡ | ⚡ ⚡ ⚡ ⚡ ⚡ | ⚡ ⚡ ⚡ ⚡ |
| **Context Window** | **272K** | **128K** | **400K** | **400K** | **400K** | **400K** |
| **Reasoning Tokens** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| **Pricing: Input** (per 1M) | **$2.50** | **$1.75** | **$0.75** | **$0.20** | **$0.05** | **$0.25** |
| **Pricing: Cached** (per 1M) | **$0.25** | **$0.18** | **$0.08** | **$0.02** | **$0.01** | **$0.03** |
| **Pricing: Output** (per 1M) | **$15.00** | **$14.00** | **$4.50** | **$1.25** | **$0.40** | **$2.00** |

## Notes & Definitions

- **Reasoning (Intelligence Index):** A relative score from 1 to 5 dots based on advanced multi-step logic performance. Level 5 is frontier-level.
- **Speed (Output Velocity):** A relative score from 1 to 5 lightning bolts based on throughput and time to first token. Level 5 is effectively real-time.
- **Context Window:** The total amount of text the model can process at once.
- **Reasoning Tokens:** Indicates that the model uses internal reasoning tokens before producing the final answer.

## Allocation Principles

- Model allocation is a leverage-economics decision. Choose the model or model mix that maximizes expected outcome quality for the task.
- Context quality is one of the highest-leverage determinants of outcome quality.
- The purpose of `.audit_board` is not archival completeness. It is to engineer, preserve, and route the most strategically relevant context for each agent and task.
- A weaker agent with cleaner, sharper, more relevant context can outperform a stronger agent operating inside clutter, noise, or irrelevant history.
- For the highest-value fronts, the forge should be willing to spend significant effort creating best-in-class context packages before deploying the strongest available agent or model mix.
- Context engineering is not support work or note-taking. It is a primary operational weapon for improving judgment, proof quality, and final outcomes.
- Different models create different forms of leverage through capability, context window, speed, and execution characteristics. Those differences should drive allocation.
- High-stakes work should receive the strongest useful leverage profile, not automatically the single highest-capability model.
- Broad scanning, context expansion, synthesis, contradiction pressure, and proof compression can each justify different model mixes if they improve final quality.
- Price is not an optimization target here, but it is still part of leverage economics because it helps explain when scaling a model mix unlocks disproportionately better outcomes.
- Use `gpt-5.4` when judgment quality, deep synthesis, contradiction collapse, or proof compression dominates.
- Use `gpt-5.4 mini` or `gpt-5 mini` when strong subagent reasoning is needed at scale with large context.
- Use `gpt-5.3-codex-spark` when latency matters more than maximal reasoning depth.
- Use `gpt-5.4 nano` or `gpt-5 nano` when broad option generation, scan fanout, clustering, or simple high-volume work dominates.
- Think in leverage: once models are allocated by task fit rather than rank, the design space opens up.

## Neutral Terms

- `high-capability` for synthesis-heavy, judgment-heavy, proof-sensitive work
- `high-throughput` for broad fanout, combinatorics, clustering, and option expansion
- `balanced-capability` for strong general subagent work where context and speed both matter
- `low-latency` for rapid execution loops where time matters more than depth
