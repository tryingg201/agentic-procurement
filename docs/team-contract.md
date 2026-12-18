# Team ownership

## Procurement branch — Alaa
- Implement Procurement Agent (inventory, offers, supplier allocation and bounded replanning).
- Procurement tools: organization profile, inventory, supplier search/offer, purchase history and simulated order creation.
- Procurement database entities and fictional fixtures.
- Orchestration, persistent state, MCP integration, Streamlit UI, Docker Compose.
- 25 procurement test cases and 15 retrieval queries; own unit tests and prompt improvement.

## Compliance branch — Fathy
- Implement Compliance Agent (budget, policies, permission checks, vendor eligibility and approval requirements).
- Compliance tools, policies/budgets/users/approvals/audit entities and fictional fixtures.
- Human approval enforcement, tenant isolation, security and MAESTRO threat model.
- Evaluation runner, 25 compliance test cases, 15 retrieval queries, CI, monitoring, 300+ session simulator and red teaming.
- Own unit tests and prompt improvement.

## Joint
- Model comparison, single vs multi-agent ablation, held-out test split, at least 5 runs per case, 20% adversarial/edge, judge agreement, 5-user UX test, drift, shadow/canary, three RCAs, final integration and demo.
- Both use the same initial contract. Build against local fixtures and mocks until integration; final metrics must use the real integrated agents, not mocks.
- Do not edit the other member's directories without coordination. Shared changes go through a small PR to main; both branches merge main before integration.
- Deadline target: 20 December 2026.

## Directory ownership
| Path | Owner |
|---|---|
| app/procurement/, app/orchestrator/, app/mcp/, app/ui/ | Alaa |
| app/compliance/, app/security/, monitoring/, simulator/, .github/workflows/ | Fathy |
| app/shared/, docs/ | joint contract; coordinate changes |
| data/procurement/, tests/procurement/, evals/procurement/ | Alaa |
| data/compliance/, tests/compliance/, evals/compliance/, evals/runner/ | Fathy |

Use separate migrations with unique identifiers; coordinate foreign keys and migration order. No real PII or secrets. Keep held-out cases out of prompts.
