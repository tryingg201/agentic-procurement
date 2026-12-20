# Intelligent Procurement Agent

Sector-agnostic, simulated procurement capstone with bank and technology-company profiles.

## Architecture
Two LLM agents: Procurement (planning and supplier selection) and Compliance (policy, risk and approval requirements). A bounded programmatic orchestrator routes between them, persists state, and enforces approval before purchase-order creation. No live payments or real supplier integrations. RAG and web search are not required.

## Branches
- `main`: shared baseline and final integrated submission.
- `feature/procurement`: procurement agent, tools, inventory/supplier data, orchestration, MCP integration, UI and Docker.
- `feature/compliance`: compliance agent, tools, policies, budget/approval data, security, evaluation runner, monitoring, traffic simulation and CI.

See [team ownership](docs/team-contract.md) and [shared interfaces](docs/interfaces.md).

## Quick start
```bash
docker compose up --build    # database, monitoring stack (Grafana :3000, Prometheus :9090) and the 320-session traffic simulator
```
Local development without Docker: set `DATABASE_URL`, apply `data/procurement/*.sql` then `data/compliance/*.sql`, then:
```bash
pip install -r requirements-procurement.txt -r requirements-compliance.txt
python -m pytest -q tests
python -m app.compliance.eval_runner --model scripted --runs 5        # add --model live with LLM_PROVIDER/LLM_MODEL set
python -m app.security.redteam
python evals/runner/retrieval_eval.py
```

## Status
- Procurement agent, tools, MCP and evaluation: see `docs/m*-procurement-*.md` and `docs/c11-prompt-improvement.md`.
- Compliance agent, approval gate, security, monitoring, simulator and CI: see
  [compliance architecture](docs/compliance-architecture.md), [monitoring](docs/monitoring.md),
  [MAESTRO threat model](docs/maestro-threat-model.md), [RCAs](docs/rca.md) and the [rubric map](docs/rubric-compliance.md).
- Pending integration: LangGraph orchestrator and Streamlit UI (procurement branch). Live-LLM metrics are reported only
  from `--model live` runs; scripted-model results validate the pipeline, not model quality.

## Security
Never commit secrets. Set credentials locally via environment variables; use fictional data only. Purchase orders are simulated and require authenticated, plan-bound approval.
