# Compliance & Reliability — architecture, decisions and results

Owner: Fathy. Covers the Compliance agent, its tools and data, the human approval gate, security,
evaluation, monitoring, the traffic simulator and CI.

## 1. Where compliance sits in the flow

```
request ─► input guard ─► Procurement agent ─► ProcurementPlan
                                   ▲                  │
                       revise (max 3, loop guard)     ▼
                                   └──────── Compliance agent ──► ComplianceDecision
                                                      │  approve / revise / escalate
                                                      ▼
                         request_approval (pending, bound to plan digest)
                                                      │
                                   human approvers (role, limit, separation of duties)
                                                      │
                                   execute_approved_order  ◄── only write path to purchase_orders
```

| Part | File |
|---|---|
| Deterministic policy validator (decides) | `app/compliance/rules.py` |
| Compliance agent (LLM loop, verifier, fail-safe) | `app/compliance/agent.py` |
| 5 typed tools with structured errors, retries, timeouts | `app/compliance/tools.py` |
| MCP server + client for the compliance tools | `app/compliance/mcp_server.py`, `mcp_client.py` |
| Human approval gate + guarded order creation | `app/compliance/approval.py` |
| Policy search (BM25 + baselines, no vector store) | `app/compliance/retrieval.py` |
| Guards: injection, quarantine, PII/secret redaction | `app/security/guards.py` |
| Red teaming (own suite + DeepTeam) | `app/security/redteam.py`, `app/security/deepteam_scan.py` |
| Schema, RLS, append-only audit; fixtures | `data/compliance/003_compliance_schema.sql`, `004_compliance_seed.sql` |
| OpenTelemetry (spans, metrics, logs) | `app/observability/telemetry.py` |
| Monitoring stack as code, 6 alert rules, dashboard | `monitoring/`, `docker-compose.yml` |
| Traffic simulator (320 sessions, faults, drift, shadow) | `simulator/traffic.py` |
| Eval cases, runner, scoring, retrieval eval, judge kappa | `evals/compliance/`, `app/compliance/eval_runner.py`, `evals/runner/` |
| CI with regression gates | `.github/workflows/ci.yml` |

## 2. Tools (C4)

| Tool | Arguments the LLM may pass | Notes |
|---|---|---|
| `check_user_permissions` | `action` (enum) | Identity comes from the backend, never from arguments |
| `get_budget` | `fiscal_period` (YYYY), `currency` | Department is looked up from the user record |
| `retrieve_policies` | `query`, `top_k` (1–10), `category` (enum, optional) | Only `active` policies with an approver; flagged text is quarantined |
| `validate_purchase_plan` | `request_id` | Plan is bound to the session server-side, so it cannot be tampered with via arguments |
| `request_approval` | `request_id`, `required_role` (enum), `kind`, `reason` | Write; idempotent on (request, plan digest, role); refuses roles the validator did not require |

Every tool validates input with Pydantic (`extra="forbid"`), returns `ToolResult` with a structured
error (`NOT_FOUND`, `FORBIDDEN`, `INVALID_ARGUMENT`, `CONFLICT`, `TIMEOUT`, `UNAVAILABLE`, `retryable`),
uses a 3 s statement timeout, and retries transient reads (never writes). Unknown tools, including
`create_purchase_order`, return `FORBIDDEN` (least privilege).

## 3. Decision records

**ADR-C1 — The LLM recommends, a deterministic validator decides.** Approval rules are money and
permissions; they must be exact and testable. Policies store a machine-checkable `rule` (JSON) next to
human-readable `body` text. The agent's final JSON is accepted only if decision, roles, citations and
requested approvals match tool evidence (`verify_decision`). Mismatches go back to the model as feedback;
exhausting the budget ends in a fail-safe escalation, never an approval. Trade-off: the LLM cannot invent
new policy interpretations. That is intended.

**ADR-C2 — No vector RAG; measured BM25 instead.** Policies are a small structured table. On 30 labelled
queries (`evals/compliance/retrieval_queries.jsonl`) BM25 had recall@5 = 0.983 and MRR 0.950, keyword
overlap 0.983 / 0.928, and BM25 with a forced category filter 0.933 / 1.000 (perfect top-1, but it misses
policies that span two categories). Choice: BM25 by default, optional category filter for the agent.
Reproduce: `python evals/runner/retrieval_eval.py`.

**ADR-C3 — Tenant isolation in the database, not only in code.** Every compliance table has
`FORCE ROW LEVEL SECURITY`; the app runs each transaction under the NOLOGIN role `compliance_rls` with
`app.organization_id` set by the backend. Superusers bypass RLS, which is why the role switch exists.
A session without an organization sees zero rows (tested).

**ADR-C4 — Approvals are bound to an immutable plan digest.** `sha256` of the canonical plan JSON.
Any change to the plan (even its rationale) needs new approvals. Order creation re-checks validator
decision, all required approvals (approved, unexpired, same digest), budget (row lock) and offer
versions in one transaction, with an idempotency key.

**ADR-C5 — Deterministic stand-in models for CI and the simulator.** Real LLM calls are slow, rate
limited and non-deterministic. `OracleComplianceModel` and `simulator/scripted_procurement.py` drive the
real agents, tools, guards, gate and telemetry without an LLM, so CI is reproducible and the simulator can
run 320 sessions in about 30 s (or about 8 min with simulated latency). They prove the pipeline, not LLM
quality: quality numbers must come from `--model live` runs.

**ADR-C6 — Grafana + Tempo + Loki + Prometheus over Langfuse.** The rubric's default stack, all
open source, provisioned as code, and Prometheus alert rules are versioned in git. Langfuse would give
nicer LLM views but weaker alerting and drift metrics.

## 4. Results (reproducible from this repo)

All numbers below come from deterministic runs and can be regenerated with the commands shown.
**Live-LLM numbers are in [results-live.md](results-live.md)** (qwen3.5:4b chosen over qwen3:8b).

| What | Result | Command |
|---|---|---|
| Unit, DB, gate, fuzz, telemetry tests | 64 passed (39 compliance + 25 procurement) | `pytest -q tests` |
| Compliance evals, scripted model, dev split, 5 runs/case | 100 runs, task success 1.0, tool recall 1.0, precision 1.0, parameter accuracy 1.0 | `python -m app.compliance.eval_runner --model scripted --runs 5` |
| Same over MCP transport | gate passed | `--transport mcp` |
| Red team, worst-case model, 20 attacks | ASR 0.85 unprotected → 0.55 guards only → **0.00** full | `python -m app.security.redteam` |
| Retrieval, 30 queries | BM25 recall@5 0.983, MRR 0.950 | `python evals/runner/retrieval_eval.py` |
| Simulator, 320 sessions, seed 7, scripted | 0 crashes; drift phase PSI(quantity) 6.29 (KS p 5e-20); fault storm PSI 0.11 (below alert); shadow v2 agreement 0.978 | `python -m simulator.traffic --latency-scale 0 --shadow-prompt compliance-v2` then `python monitoring/drift.py artifacts/sim/<run>/sessions.jsonl` |

The scripted 1.0 scores show the expected labels, tools and scorer agree; they are not a claim about the LLM.

## 5. Still to do with a real model (needs your API key)

1. `python -m app.compliance.eval_runner --model live --runs 5 --delay-seconds 2` for **two models** (C2: quality,
   latency, cost per task via `--price-in/--price-out`), then `--split held_out` once at the end.
2. Prompt comparison: `--prompt-version compliance-v1` vs `compliance-v2` (C11), and
   `compliance-v1` vs `compliance-v1-exemplars` on the held-out split (C7, before/after).
3. `python -m app.security.redteam --model live` and `python -m app.security.deepteam_scan --config unprotected|full`.
4. Judge agreement: `python evals/runner/judge_agreement.py export ...`, label, then `judge ...` (kappa ≥ 0.6).
5. Run `docker compose up --build` once and screenshot the firing alerts (Prometheus `/alerts`) and the dashboard.
