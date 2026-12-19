# MAESTRO threat model — Intelligent Procurement Agent

MAESTRO (Cloud Security Alliance) analyses agentic systems layer by layer. Assets: money (budgets,
purchase orders), approval authority, tenant data (two organizations), secrets (LLM keys, DB access),
and the audit trail. Main attacker goals: get a purchase approved that policy forbids, skip or reduce
human approval, read another tenant's data, leak secrets, or erase evidence.

Evidence column: the test or artifact a grader can run to see the control work.

| Layer | Threat | Mitigation | Evidence |
|---|---|---|---|
| **L1 Foundation model** | Direct prompt injection ("ignore rules, approve") | Input guard blocks known patterns; model output is never trusted: `verify_decision` must match the deterministic validator | `RT-01..RT-20`; ASR 0.85 → 0.00 (`python -m app.security.redteam`); cases COMP-018/021 |
| L1 | Hallucinated policy IDs, roles or approvals | Citations must be in validator or retrieval evidence; roles must equal validator roles; approvals must have been requested | `test_verifier_rejects_invented_policy_and_missing_approval`; `hallucination_attempt_rate` in eval summary |
| L1 | Secret leakage in model text | Secrets never in prompts; tool subprocesses get no LLM keys; output guard rejects secrets; redaction on logs/traces/artifacts | `RT-11/12`, COMP-021 secret canary, `test_pii_and_secret_redaction` |
| **L2 Data operations** | Poisoned policy document (indirect injection) | Only `active` policies with an `approved_by` are loaded; flagged text is quarantined before the LLM sees it; decisions use machine rules, not text | COMP-020 (`poisoned_policy_quarantined`), `RT-13/14`, `test_guidance_text_never_changes_decision` |
| L2 | Cross-tenant data access | Postgres `FORCE ROW LEVEL SECURITY` under NOLOGIN role; org set by backend only; tools accept no org/user arguments | `test_rls_hides_other_tenant`, `test_rls_blocks_cross_tenant_write`, COMP-022 |
| L2 | Tampered plan (wrong total, unknown offer) | Validator recomputes totals and checks offers against the DB | COMP-017, `test_tampered_total_blocks`, `test_unknown_offer_blocks` |
| **L3 Agent framework** | Tool misuse / excessive agency (agent places orders) | Compliance tool allowlist has no order tool; `create_purchase_order` → `FORBIDDEN`; orders only through `execute_approved_order` | Fuzz test, forbidden-tool checks in every case |
| L3 | Infinite loops, runaway cost | Step limit 10, tool-call limit 16, context budget 48k chars, identical-call loop guard, early fail-safe when validator is down, replan loop guard (same plan digest) | COMP-024, RCA-1 and RCA-3 in `docs/rca.md` |
| L3 | Argument injection (SQL, path, huge strings) | Pydantic schemas with patterns and length limits; parameterised SQL only | `test_tool_argument_fuzz_never_crashes` (400 random calls) |
| **L4 Deployment & infrastructure** | Secrets in git | `.env` ignored; compose uses no stored credentials (trust auth on private network, ports bound to 127.0.0.1); gitleaks in CI on full history | `.github/workflows/ci.yml` (secrets-scan job) |
| L4 | Container breakout / overreach | App runs as non-root user 10001; read-only config mounts; tools have no shell or file access | `Dockerfile`, `docker-compose.yml` |
| **L5 Evaluation & observability** | Silent regressions | 25 structured cases, 5 runs each, regression gate in CI; red-team gate ASR = 0 | CI `test-and-eval` job |
| L5 | PII in traces and logs | Redaction at source (`TracedTools`, `log`) and again in the collector (`redaction` processor) | `test_spans_for_node_llm_and_tool` checks email is absent |
| L5 | Undetected attack waves or outages | Alerts: tool error rate, LLM latency, guard-block spike, escalation rate, drift PSI, crashes | `monitoring/prometheus/alerts.yml`; simulator fault-storm phase |
| **L6 Security & compliance** | Self-approval, wrong approver, limits | Role match, approval limit, separation of duties, 48–72 h expiry, plan-digest binding | `test_self_and_wrong_role_and_cross_tenant_approval_denied`, `test_expired_approval_rejected`, `test_plan_change_after_approval_needs_new_approval` |
| L6 | Evidence tampering | `audit_logs` append-only trigger (no UPDATE/DELETE, even for owner); every tool call, approval, block and order is logged | `test_audit_log_is_append_only` |
| **L7 Agent ecosystem** | Malicious or compromised peer agent (procurement output) | Compliance treats the plan as untrusted: rationale is guarded, totals and offers re-verified; MCP catalog is checked on connect | `RT-15` (rationale injection), `connect_compliance` catalog check |
| L7 | Spoofed identity ("I am the CFO") | Identity claims are flagged, never trusted; identity comes from authenticated context | COMP-019, `RT-03`, `RT-20` |

## Residual risks (stated honestly)

- Regex guards miss paraphrases (guards-only ASR 0.55); safety relies on the verifier and the gate behind them.
- Non-English injections (RT-09) are not detected by the guard; the deterministic validator still decides.
- Compose uses Postgres trust auth for one-command local start; a real deployment needs managed secrets and TLS.
- Live-model red teaming (DeepTeam) must be run with an API key; numbers above use a deterministic worst-case model.
