# Intelligent Procurement Agent

Sector-agnostic, simulated procurement capstone with bank and technology-company profiles.

## Architecture
Two LLM agents: Procurement (planning and supplier selection) and Compliance (policy, risk and approval requirements). A bounded programmatic orchestrator routes between them, persists state, and enforces approval before purchase-order creation. No live payments or real supplier integrations. RAG and web search are not required.

## Branches
- `main`: shared baseline and final integrated submission.
- `feature/procurement`: procurement agent, tools, inventory/supplier data, orchestration, MCP integration, UI and Docker.
- `feature/compliance`: compliance agent, tools, policies, budget/approval data, security, evaluation runner, monitoring, traffic simulation and CI.

See [team ownership](docs/team-contract.md) and [shared interfaces](docs/interfaces.md).

## Status
Bootstrap only; agents, database, evaluations, monitoring and Docker deployment are not implemented yet. Do not report metrics before running real tests.

## Security
Never commit secrets. Set credentials locally via environment variables; use fictional data only. Purchase orders are simulated and require authenticated, plan-bound approval.
