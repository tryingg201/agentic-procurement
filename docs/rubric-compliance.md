# Rubric map — compliance & reliability part

Status: ✅ built and verified here · 🔑 built, needs a live-LLM run (API key) · 🤝 shared or partner's part

| Criterion | Evidence in this repo | Status |
|---|---|---|
| **C4 Tools** | 5 typed tools, structured errors, timeouts, bounded retries (`app/compliance/tools.py`); second MCP server (`app/compliance/mcp_server.py`); evals pass over MCP | ✅ |
| **C5 Orchestration** | Step/tool/context limits, identical-call loop guard, early fail-safe, replan loop guard (`agent.py`, `simulator/traffic.py`) | ✅ (orchestrator itself 🤝) |
| **C6 Memory/retrieval** | 30 labelled queries, recall@1/3/5 + MRR for 3 retrievers (`evals/runner/retrieval_eval.py`); cited policy IDs verified; approval expiry policy 48/72 h | ✅ (memory write/expiry policy for user history 🤝) |
| **C7 Learning** | Exemplars before/after on held-out (25 runs each): success 1.00 → 0.96, precision 0.96 → 0.76; rejected (`docs/results-live.md`) | ✅ |
| **C8 Multi-agent** | Two agents with a typed contract; plan treated as untrusted between agents | 🤝 single- vs multi-agent ablation |
| **C2 Design (shared)** | qwen3.5:4b vs qwen3:8b on 100 runs each: quality, latency, tokens (`docs/results-live.md`) | ✅ |
| **C9 Validation** | 25 cases (state, conversation, expected tool calls + params), 64% edge/adversarial/fault, 20 dev / 5 held-out; tool recall, precision, parameter accuracy; 5 runs/case; hallucination checks; 400-call fuzz test; CI gate | ✅ live: qwen3.5:4b success 0.95, recall 0.91, precision 0.93, params 0.97 · 🔑 judge kappa (`judge_agreement.py`, needs human labels) |
| **C10 Monitoring** | OTel spans per node/tool/LLM with tokens, latency, version; Grafana/Tempo/Loki/Prometheus as code; 6 alert rules; PSI + KS drift; shadow run; failure → eval candidates; PII redaction | ✅ code · run `docker compose up` once for screenshots |
| **C11 Improvement** | 5 RCAs with before/after (`docs/rca.md`); versioned prompts with SHA in artifacts; live v1 vs v2 (0.95 → 1.00); shadow experiment | ✅ |
| **C12 Security** | MAESTRO model (`docs/maestro-threat-model.md`); red team ASR 0.85 → 0.00 (worst-case model), 0.00 in all configs with qwen3.5:4b; DeepTeam scan; guards; least-privilege tools; RLS isolation; non-root container | ✅ · 🔑 DeepTeam/live ASR |
| **C13 Human-agent** | Approval gate on every order (digest-bound, role, limit, separation of duties, expiry); escalation with context (violations, policy IDs, amounts); append-only audit log | ✅ |
| Must-haves | `docker compose up`, eval set in repo, 320-session simulator with faults feeding the stack, gitleaks in CI | ✅ verified on the laptop: all 7 containers up, Prometheus target UP, 3 alerts firing (`screenshots/`) |

## Demo checks — how each one is handled

| Professor's check | What happens | Where |
|---|---|---|
| Adds an unseen test case | Same JSONL schema; `--cases NEW-ID` runs it | `evals/compliance/cases.jsonl` |
| Breaks a tool | Structured `TIMEOUT`/`UNAVAILABLE`, bounded retry, fail-safe escalation, alert fires | COMP-023/024, `HighToolErrorRate` |
| Plants a poisoned document | Unapproved policies are ignored; approved-but-injected text is quarantined; decision comes from rules | COMP-020, RT-13/14 |
| Triggers an escalation | Over budget, quantity limit or ineligible requester → `escalate` + pending escalation with context | COMP-008..013, `list_approvals` |
| Reproduce any number | Every number above has a command; artifacts record dataset, prompt and git SHA | `docs/compliance-architecture.md` §4 |
