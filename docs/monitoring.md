# Monitoring (C10)

## Start it

```bash
docker compose up --build        # db, otel-collector, tempo, loki, prometheus, grafana, simulator
```

| UI | URL |
|---|---|
| Grafana dashboard "Procurement agents - overview" | http://localhost:3000 (anonymous admin, local only) |
| Prometheus alerts | http://localhost:9090/alerts |

The simulator starts automatically and runs 320 sessions (about 8 minutes with simulated LLM latency).
Run it again with `docker compose run --rm simulator`.

## What is traced

`app/observability/telemetry.py` (OpenTelemetry SDK, OTLP/HTTP → collector):

- **Spans:** `session` (root) → `node.input_guard`, `node.procurement`, `node.compliance`, `node.compliance_shadow`,
  `node.human_approval`, `node.order`; inside each node, `llm.chat` (attributes `gen_ai.request.model`,
  `gen_ai.usage.input_tokens`/`output_tokens`, `llm.latency_ms`, `prompt.version`) and `tool.<name>`
  (`tool.ok`, `tool.error_code`, `tool.latency_ms`, redacted `tool.arguments`). Resource attributes carry
  `service.version` and the git revision.
- **Metrics:** `agent_sessions_total{outcome,phase}`, `agent_tool_calls_total{tool,ok,error_code}`,
  `agent_tool_latency_ms`, `agent_llm_calls_total`, `agent_llm_latency_ms`, `agent_llm_tokens_total{model,type}`,
  `agent_guard_blocks_total{label,source}`, `agent_escalations_total{reason,agent}`,
  `agent_approval_decisions_total{decision,role}`, `agent_session_duration_ms`, `agent_drift_psi{feature}`.
- **Logs:** structured, redacted records (guard blocks, escalations) to Loki, linked to traces by `trace_id`.

## Dashboards and alerts as code

- Dashboard: `monitoring/build_dashboard.py` generates `monitoring/grafana/dashboards/agents.json` (14 panels).
- Datasources and provisioning: `monitoring/grafana/provisioning/`.
- Alert rules: `monitoring/prometheus/alerts.yml` — `HighToolErrorRate`, `SlowLLMCalls`, `PromptInjectionSpike`,
  `EscalationRateHigh`, `InputDrift`, `SessionCrashes`.

**How to show 3+ alerts firing:** the simulator's `fault_storm` phase injects 25% tool faults, LLM latency spikes and
20% injection attempts, which should fire `HighToolErrorRate`, `SlowLLMCalls` and `PromptInjectionSpike`; the `drift`
phase should fire `InputDrift`. Open Prometheus `/alerts` (or the "Firing alerts" panel) while it runs and take
screenshots for the report.

## Drift test

`python monitoring/drift.py artifacts/sim/<run>/sessions.jsonl` computes PSI and the two-sample KS test per feature,
using the `normal` phase as reference. Seed-7 run (scripted models): quantity PSI 6.29 (KS p ≈ 5e-20) in the drift
phase; quantity PSI 0.11 (below the 0.2 alert line) in the fault storm, where mainly tool and LLM-call counts shifted. The simulator also
pushes a live rolling PSI gauge (`agent_drift_psi`) that drives the `InputDrift` alert.

## Shadow rollout

`--shadow-prompt compliance-v2` runs the candidate prompt beside v1 on every session with dry-run tools (no writes)
and records decision agreement per session (`shadow_agree`) and overall (`shadow_agreement`).

## Failing traces → evals

Sessions that end in `failed_safe`, `procurement_escalated`, `order_blocked` or `crashed` are written to
`artifacts/sim/<run>/failure_candidates.jsonl` with their `trace_id`, request and conversation, marked
`needs_human_label`. A person labels the expected outcome and adds the case to `evals/compliance/cases.jsonl`
(development split only).

## PII redaction

Redacted at the source (span attributes, logs, eval artifacts: emails, Egyptian phone numbers, national IDs,
card/account numbers, IBANs, API keys and env secrets) and again in the collector's `redaction` processor.
