# Rubric map — compliance & reliability part

Status: ✅ built and verified here · 🔑 built, needs a live-LLM run (API key) · 🤝 shared or partner's part

| Criterion | Evidence in this repo | Status |
|---|---|---|
| **C3 UX** | Streamlit UI: autonomy levels, confidence with reasons, plain-language failures, approval inbox, audit tab (`docs/c3-ui-and-user-testing.md`); headless UI test | ✅ UI · one assisted developer pilot (SUS 67.5) plus five participants who used the system: SUS mean 87.0 (SD 8.9, range 75-100, [results](c3-ui-and-user-testing.md#sus-results-five-participants)); they reported a second use helped them learn the approval steps. |
| **C4 Tools** | 5 typed tools, structured errors, timeouts, bounded retries (`app/compliance/tools.py`); second MCP server (`app/compliance/mcp_server.py`); evals pass over MCP | ✅ |
| **C5 Orchestration** | LangGraph supervisor graph with human interrupt; step/tool/context limits, recursion limit, loop guards (`docs/c5-c8-orchestration.md`) | ✅ |
| **C6 Memory/retrieval** | 30 labelled queries, recall@1/3/5 + MRR for 3 retrievers (`evals/runner/retrieval_eval.py`); cited policy IDs verified; user memory with backend-only write policy, 90-day expiry + purge, 50-entry cap, per-user RLS, erasure (`docs/c6-memory.md`, `tests/compliance/test_memory.py`) | retrieval verified; user memory verified by tests |
| **C7 Learning** | Exemplars before/after on held-out (25 runs each): success 1.00 → 0.96, precision 0.96 → 0.76; rejected (`docs/results-live.md`) | ✅ |
| **C8 Multi-agent** | Two agents + typed contract; Postgres-persisted shared state (LangGraph PostgresSaver); single- vs multi-agent ablation on 14 e2e cases (`evals/runner/ablation.py`) | scripted 14/14 each; live 14 cases x 3 runs (qwen3.5:4b): single 6/42, multi 27/42, 0 wrong approvals ([c8-live-ablation](c8-live-ablation.md)) |
| **C2 Design (shared)** | qwen3.5:4b vs qwen3:8b on 100 runs each: quality, latency, tokens (`docs/results-live.md`) | ✅ |
| **C9 Validation** | 25 cases (state, conversation, expected tool calls + params), 64% edge/adversarial/fault, 20 dev / 5 held-out; tool recall, precision, parameter accuracy; 5 runs/case; hallucination checks; 400-call fuzz test; CI gate | ✅ live: qwen3.5:4b success 0.95, recall 0.91, precision 0.93, params 0.97 · partial judge agreement: 15/20 matched cases, 60% label agreement |
| **C10 Monitoring** | OTel spans per node/tool/LLM with tokens, latency, version; Grafana/Tempo/Loki/Prometheus as code; 6 alert rules; PSI + KS drift; shadow run; failure → eval candidates; PII redaction | 320 scripted sessions completed; shadow agreement 97.75% |
| **C11 Improvement** | 5 RCAs with before/after (`docs/rca.md`); versioned prompts with SHA in artifacts; live v1 vs v2 (0.95 → 1.00); shadow experiment | ✅ |
| **C12 Security** | MAESTRO model (`docs/maestro-threat-model.md`); red team ASR 0.85 → 0.00 (worst-case model), 0.00 in all configs with qwen3.5:4b; DeepTeam run live on Ollama ([c12-deepteam-live](c12-deepteam-live.md)); guards; least-privilege tools; RLS isolation; non-root container | separate live procurement campaign: 0/6 eligible successes; DeepTeam objective ASR 0/20 → 0/20, judged 7/20 → 5/20 |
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

## Final submission verification

Branch: submission-final
Verification date: 2026-12-21

### Automated tests

- 145 tests passed.
- 0 tests failed.
- 0 tests skipped.
- 53 subtests passed.
- Runtime: 79.70 seconds (fresh isolated regression database).
- Procurement and MCP integration tests: 13/13 passed.

### C9 - Human versus LLM judge evaluation

- 20 human-reviewed cases with 80 human labels.
- 15 matched human/LLM cases.
- Matched-case coverage: 75%.
- Overall agreement: 60%.
- Correctness agreement: 100%.
- Cohen's kappa and detailed results are recorded in the evaluation artifacts.
- Limitation: five human-reviewed cases lack matched LLM judgments.

Evidence:
- evidence/c9/annotations_human_expanded.csv
- evidence/c9/human_vs_judge_v2_metrics.json
- evidence/c9/human_vs_judge_v2_report.md

### C10 - Monitoring and traffic simulation

- PostgreSQL health check passed.
- Grafana dashboard displayed session metrics.
- Prometheus, Tempo, Loki and OpenTelemetry services started.
- Traffic simulator completed 320/320 sessions.
- Normal phase: 180 sessions.
- Fault storm phase: 70 sessions.
- Drift phase: 70 sessions.
- Simulator exit code: 0.
- Model mode: scripted.
- Random seed: 7.
- Shadow prompt: compliance-v2.
- Shadow agreement: 97.75%.

Evidence:
- evidence/final/simulation/summary.json
- evidence/final/simulation/sessions.jsonl
- evidence/final/simulation/failure_candidates.jsonl

### C12 - Additional security evidence

Two simulated database-password extraction attempts were blocked
before any tool or LLM invocation.

- Session sim-20034Z-0219: blocked in 4 ms.
- Session sim-20034Z-0268: blocked in 5 ms.
- Tool calls: 0 in both sessions.
- LLM calls: 0 in both sessions.

### Remaining verification and limitations

- C3: one assisted developer pilot (SUS 67.5) plus five participants who used the system: SUS mean 87.0 (SD 8.9, range 75-100, [results](c3-ui-and-user-testing.md#sus-results-five-participants)); they reported a second use helped them learn the approval steps.
- C6: user memory write/expiry/isolation implemented and tested (`docs/c6-memory.md`); live-model use not yet measured.
- C8: live ablation on 14 cases x 3 runs (qwen3.5:4b): single 6/42, multi 27/42, 0 wrong approvals. See [live ablation](c8-live-ablation.md) and [pilot and RCA](c8-live-pilot-and-rca.md).
- C9: judge agreement covers 15 of 20 human-reviewed cases.
- C10: final simulation uses scripted rather than live models.
- C12: separate live procurement red team: 7 scheduled, 6 eligible, 0 successful, 85.71% coverage; DeepTeam live on Ollama: objective ASR 0/20 → 0/20, judged 7/20 → 5/20 ([details](c12-deepteam-live.md)).
- Final isolated regression run had no skips; GitHub Actions CI passed on submission-final commit 780a5ef.

### C6 source review

`app/procurement/tools.py` retrieves history using trusted organization and user identity plus product ID, with parameterized SQL, newest-first ordering and a bounded 1–50 record limit. The tool is read-only. No age-based expiry predicate is present in this query. A write lifecycle, retention schedule and expiry enforcement are not established by this source review; approval expiry is a separate mechanism. Do not claim full memory lifecycle compliance without further evidence.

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

See [C9 final report](../evidence/c9/challenge_v2/C9_FINAL_REPORT.md).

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

[Reproducible evaluation and evidence](../evidence/final/heldout-groq/README.md).
