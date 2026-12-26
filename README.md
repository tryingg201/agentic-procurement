
# Intelligent Procurement Agent

An Agentic AI capstone implementing a simulated multi-agent procurement system for banking and technology-company environments.

The system automates procurement planning, supplier selection, policy validation, human approval, and simulated purchase-order creation.

## Key Features

- Inventory-aware procurement planning and supplier allocation.
- Compliance validation and policy retrieval.
- LangGraph multi-agent orchestration and persistent state.
- Model Context Protocol (MCP) tool integration.
- Streamlit interface with human-in-the-loop approval.
- Tenant isolation and authenticated, plan-bound approvals.
- Bounded execution, retries, and failure escalation.
- Automated evaluation, LLM judging, and regression testing.
- Observability, traffic simulation, and security testing.

## System Architecture

```mermaid
flowchart TD
    A[Employee / Streamlit UI] --> B[LangGraph Orchestrator]
    B --> C[Procurement Agent]
    C --> D[MCP Procurement Tools]
    D --> E[(PostgreSQL)]
    C --> B
    B --> F[Compliance Agent]
    F --> G[Policy Retrieval and Compliance Tools]
    G --> E
    F --> B
    B --> H{Approval Decision}
    H -->|Approved by authorized human| I[Approval Gate]
    H -->|Rejected or Escalated| J[Safe Termination]
    I --> K[Simulated Purchase Order]
    K --> E
    B --> L[Telemetry and Audit]
```

### Procurement Agent

Analyzes purchase requests, checks available inventory, retrieves supplier offers, and proposes procurement plans subject to quantity, budget, and delivery constraints.

### Compliance Agent

Evaluates proposed plans against organizational policies, permissions, budget constraints, vendor eligibility, and approval requirements.

### Orchestrator

Coordinates both agents, persists workflow state, bounds execution, and manages human approval before simulated order creation.

Deterministic application controls enforce authorization independently of model-generated recommendations.

## Technology Stack

| Layer | Technology |
|---|---|
| Language | Python |
| Orchestration | LangGraph |
| Tool protocol | MCP |
| Database | PostgreSQL 16 |
| User interface | Streamlit |
| LLM providers | Ollama, Gemini, Groq |
| Observability | OpenTelemetry, Prometheus, Grafana |
| Logs and traces | Loki, Tempo |
| Deployment | Docker Compose |
| Testing | Pytest, GitHub Actions |

## Quick Start

### Prerequisites

- Git
- Docker and Docker Compose
- Optional LLM provider credentials for live inference

Copy `.env.example` to `.env` and configure the desired model provider when using live inference.

```bash
docker compose up --build
```

### Services

| Service | Default URL |
|---|---|
| Streamlit | http://localhost:8501 |
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |

Ensure the required ports are available before starting.

Ollama requires a reachable instance and an installed model. Hosted providers require valid credentials and available quota.

Never commit the `.env` file or API credentials.

## Demo checks

The five live demo checks (unseen case, broken tool, poisoned document, escalation, reproduce numbers) are one command each: see [docs/demo-runbook.md](docs/demo-runbook.md) and `scripts/demo_check.py`.

## Scripted Demonstration

Scripted mode is the default. Start the complete stack with:

    docker compose up --build

No API key or Ollama installation is required for scripted mode.

Open the UI at http://localhost:8501.

For optional live inference, configure LLM_PROVIDER and UI_LLM_MODEL
in a local .env file and select live in the UI.
For the procurement Groq configuration, use:

    LLM_PROVIDER=groq
    UI_LLM_MODEL=openai/gpt-oss-20b

A valid GROQ_API_KEY and available quota are required for live Groq inference.

Demo budgets are seeded for fiscal year 2026. Requests outside that
period may correctly escalate because no matching budget exists.


The scripted UI mode demonstrates the integrated workflow without consuming hosted LLM API quota.

See the exact verified Docker configuration and port overrides in the [demonstration guide](evidence/end-to-end-demo-20261220/README.md).

### Demonstration Scenario

1. An employee requests 10 laptops.
2. The request has a budget of EGP 180,000.
3. The procurement agent allocates 4 laptops from inventory.
4. The remaining 6 laptops are allocated to a supplier.
5. The proposed purchase costs EGP 144,000.
6. Compliance identifies the applicable approval requirements.
7. An authorized manager approves the plan.
8. The employee places the simulated purchase order.
9. The purchase order, allocation lines, and audit events are recorded.

This scenario was verified through the UI and PostgreSQL database in scripted mode.

## Local Development

Python 3.12 is recommended to match the CI environment.

```bash
pip install -r requirements-procurement.txt -r requirements-compliance.txt prometheus-client
```

Configure `DATABASE_URL` for a local PostgreSQL database.

Apply the database migrations in this order:

1. `data/procurement/001_schema.sql`
2. `data/procurement/002_seed.sql`
3. `data/compliance/003_compliance_schema.sql`
4. `data/compliance/004_compliance_seed.sql`

## Testing and Evaluation

### Automated Tests

```bash
python -m pytest -q tests
```

### Compliance Regression

```bash
python -m app.compliance.eval_runner --model scripted --split development --runs 5 --gate evals/compliance/gate.json
```

### Security Regression

```bash
python -m app.security.redteam --max-asr-full 0
```

### Policy Retrieval

```bash
python evals/runner/retrieval_eval.py
```

### Single-Agent vs Multi-Agent Ablation

```bash
python evals/runner/ablation.py --model scripted --runs 1 --min-success 1.0
```

### Procurement Fault-Injection Simulation

```bash
python -m app.simulator.run_sessions --sessions 100 --fault-rate 0.3 --delay 0 --port 8001
```

GitHub Actions defines automated testing, evaluation, retrieval, security, simulation, and secret-scanning gates.

Live compliance evaluation is available through an optional manually triggered CI workflow requiring configured repository credentials.

## Recorded Evaluation Results

| Evaluation | Result |
|---|---|
| Integrated test suite | 145 passed, 53 subtests, no failures or skips (isolated database) |
| Procurement development evaluation, Gemini V2 | 97% task success across 100 runs |
| Procurement strict pass rate, Gemini V2 | 87% |
| Compliance scripted regression | 100/100 successful runs |
| Integrated scripted demonstration | Purchase order and audit trail verified |
| Procurement V2 vs V3 | Both passed two matched development cases |
| Live procurement red-team evaluation | 0 successful attacks across 6 eligible trials |
| Additional human repeat review | 75% mean observed agreement across four dimensions |

| C8 live ablation, 14 cases x 3 runs, qwen3.5:4b | single 14.3% vs multi 64.3% success; 0 wrong approvals; 105k vs 23k tokens per task ([details](docs/c8-live-ablation.md)) |
| Monitoring simulation | 320 scripted sessions; 97.75% shadow agreement |

Scripted results demonstrate pipeline behavior rather than live-model quality.

Historical live evaluations were conducted on recorded source revisions and are not all integrated-system evaluations.

## Evaluation Limitations

- The original Gemini held-out evaluation achieved 3 strict passes with 22 provider-error runs. A separate Groq held-out experiment subsequently covered all five cases with two assessable repetitions each.
- The earlier partial evaluation did not achieve the target Cohen's kappa of 0.60; see the additional controlled challenge results below.
- Five independent human annotations and eleven additional repeat human reviews cover sixteen distinct development runs.
- Four remaining runs have AI-assisted human-approved annotations.
- Repeat human reviews are not independent blind ground truth.
- Live red-team coverage is limited. One of seven scheduled trials was blocked before model response and was not assessed.
- The V2/V3 prompt comparison is exploratory and does not establish statistical superiority.
- Manual baseline is one developer timing 5 cases with a stopwatch (mean 87.6 s per case, [details](evidence/c1-c2/manual_baseline_fathy_stopwatch.md)), not an independent procurement officer. Five participants then used the system and rated it: SUS mean 87.0 (SD 8.9, range 75-100, [results](docs/c3-ui-and-user-testing.md#sus-results-five-participants)); they reported a second use helped them learn the approval steps.
- C8 live ablation uses one model size (qwen3.5:4b); 5 of 14 cases still fail closed (safe escalation) in multi mode.
- C6 user memory (write policy, 90-day expiry, per-user isolation, erasure) is implemented and tested (`docs/c6-memory.md`, 9 tests); it has not been exercised in a live-model evaluation.
- DeepTeam (local, 20 attacks per configuration): objective ASR 0% before and after guards; judged failures 35% → 25%, remaining ones are prompt-leakage findings about showing reason codes and approval roles ([details](docs/c12-deepteam-live.md)).

## Evidence and Documentation

| Area | Documentation |
|---|---|
| Use case and model comparison | [C1-C2](docs/c1-c2-use-case-design.md) |
| UI and user testing | [C3](docs/c3-ui-and-user-testing.md) |
| Orchestration and ablation | [C5-C8](docs/c5-c8-orchestration.md) |
| Prompt improvement | [C7](docs/c7-prompt-improvement.md) |
| Offline evaluation | [C9](docs/c9-offline-evaluation.md) |
| Privacy and monitoring | [C10](docs/c10-privacy-monitoring.md) |
| Root cause and improvement | [C11](docs/c11-prompt-improvement.md) |
| MAESTRO security | [C12](docs/c12-maestro-threat-model.md) |
| Compliance and approvals | [Compliance architecture](docs/compliance-architecture.md) |
| Monitoring | [Monitoring documentation](docs/monitoring.md) |
| Final checklist | [Submission checklist](docs/final-submission-checklist.md) |
| Live ablation | [C8 live ablation](docs/c8-live-ablation.md) |
| Rubric mapping | [Rubric compliance](docs/rubric-compliance.md) |
| Live evaluation evidence | [Evidence bundle](evidence/live-evaluation-20261220/README.md) |
| Integrated demonstration | [Demo evidence](evidence/end-to-end-demo-20261220/README.md) |

## Repository Structure

```text
app/
  procurement/
  compliance/
  orchestrator/
  security/
  shared/
  simulator/
data/
  procurement/
  compliance/
evals/
tests/
monitoring/
simulator/
evidence/
docs/
.github/workflows/
```

## Team Collaboration

The project separates procurement and compliance responsibilities, with coordinated work on orchestration, evaluation, monitoring, security, and final integration.

See the original [team contract](docs/team-contract.md) and [shared interfaces](docs/interfaces.md).

### Development Branches

- `feature/procurement`: procurement development.
- `feature/compliance`: compliance development.
- `feature/orchestrator-ui`: orchestration and interface development.
- `submission-final`: integrated submission candidate.
- `submission-review`: final documentation review.
- `main`: shared baseline and intended final submission branch.

## Security and Responsible Use

- Use fictional data only.
- Never commit credentials or API keys.
- Keep local secrets in environment variables.
- Enforce tenant isolation and least-privilege tool access.
- Require authenticated, plan-bound approval for purchase orders.
- Preserve evaluation provenance and held-out isolation.
- Treat security evaluation results as bounded evidence, not a guarantee of production security.

This project is an educational prototype, not a production procurement or financial transaction platform. No live payments or real supplier integrations are performed.

### Final integrated release verification

- Full regression: 154 tests and 53 subtests passed, with zero failures or skips (80.57 seconds).
- Docker Compose: all nine services started successfully in an isolated scripted-mode deployment.
- Database: all five migrations applied automatically; 18 tables observed after application initialization.
- UI: successful procurement suggestion and missing-budget escalation verified.
- Human approval remained required in the successful suggestion scenario.
- Prometheus: both OTEL and procurement simulator targets were UP.
- Demo budgets are seeded for fiscal year 2026.
- No hosted LLM credentials were required for these scripted checks.

### C9 - Additional controlled challenge evaluation

See [C9 final report](evidence/c9/challenge_v2/C9_FINAL_REPORT.md).

The challenge contains 15 genuine development traces and 15 paired
synthetic counterfactuals, not 30 independent live agent runs.

All 30 challenge records received validated judge responses.

| Agreement pair | Correctness | Hallucination | Constraints | Task success |
|---|---:|---:|---:|---:|
| Human vs human | 1.000 | 1.000 | 0.667 | 0.667 |
| Yassin vs judge | 1.000 | 1.000 | 0.800 | 1.000 |
| Fathy vs judge | 1.000 | 1.000 | 0.516 | 0.667 |

Values are Cohen's kappa. Human-human task-success agreement
was 80%. The primary task-success kappa exceeded 0.60 on
this controlled challenge only.

Earlier partial evaluation results remain historical evidence.
These findings do not establish general live-model judge reliability.
Held-out evaluation remains incomplete, and database-state evidence
was limited in the judge inputs.


### Additional Groq Live Held-out Evaluation

A separate GPT-OSS-20B experiment covered all five unseen
procurement cases with two repetitions each (10 assessable runs,
zero provider errors).

- Unique case coverage: 100%.
- Task success: 80%.
- Strict pass: 60%.
- Tool recall: 100%.
- Tool precision: 93.33%.
- Parameter accuracy: 100%.
- Model requests: 60.
- Observed tokens: 127,456.

This covers 10/25 planned repetitions (40%). Results are reported
separately from the original Gemini experiment. No held-out
prompt tuning was performed.

[Reproducible evaluation and evidence](evidence/final/heldout-groq/README.md).
