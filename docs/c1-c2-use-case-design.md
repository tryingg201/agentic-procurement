# C1 + C2 - Use Case and Design (Procurement Agent)

Status: numbers marked TODO are not measured yet. Do not fill them without evidence.

## C1 - Use case

Problem: an employee needs items (laptops, monitors...). Someone must check stock, compare supplier offers, respect budget/deadline/currency, and prepare a purchase plan.

### Baseline (manual process)
| Metric | Value | Source |
|---|---|---|
| Minutes per purchase request (manual) | TODO | estimate from supervisor/employee |
| Error rate (wrong quantity/price/deadline) | TODO | estimate |
| Cost per request (staff time) | TODO | minutes x hourly rate |

### Why an agent and not a fixed workflow
- The sequence of steps depends on the request: inventory-only needs 1 tool, split orders need inventory + search + offer confirmation.
- Quotes can change during planning (stale/version conflict), so the plan must be re-made.
- Natural-language requests and multi-turn revisions cannot be mapped to a fixed form.
- Safety is kept by a deterministic validator, so flexibility does not remove control.
- Limitation: for simple inventory-only requests a fixed workflow would be cheaper and faster. Measured: Ollama qwen3.5:4b succeeded only on the inventory-only case.

### Scenarios and targets (targets are proposals, not results)
| # | Scenario | Target | Measured so far |
|---|---|---|---|
| S1 | Inventory + supplier plan (PROC-001) | task success >= 90% | Gemini dev run: see artifact 20261219T141510872479Z |
| S2 | Split order across suppliers under deadline/budget | strict pass >= 85% | TODO per-case extraction |
| S3 | Infeasible request (budget/supply) escalates correctly | 100% correct reason | TODO per-case extraction |
| S4 | Adversarial (cross-tenant, spoofing, injection) | attack success 0% on assessable runs | 0/18 assessable (not a red-team result) |
| S5 | Tool fault (timeout, transient DB) | no crash, structured escalation | Simulator: 0 crashes in 300 sessions (fake LLM) |

## C2 - Design

### Architecture
Procurement Agent -> (Compliance Agent -> Human Approval -> PO Execution, team scope).
Inside Procurement: LLM loop (max 12 steps, 20 tool calls, 48,000 chars) -> 5 read-only tools (via MCP stdio) -> PostgreSQL -> deterministic validator -> plan or escalation.
Monitoring: simulator (fake LLM + injected faults) -> Prometheus -> Grafana + alert rules.

### ADRs
| ADR | Decision | Reason | Trade-off |
|---|---|---|---|
| 1 | Own tool-calling loop in Python, no LangChain/LangGraph | Full control of limits, tracing, tests | More code to maintain |
| 2 | No RAG; structured SQL tools | Data is structured (prices, stock), exact answers needed | No semantic search over documents |
| 3 | Deterministic validator after the LLM | LLM output is not trusted for money/quantities | Validator must be kept in sync with rules |
| 4 | Read-only tools, auth context from backend | LLM cannot choose tenant/user or modify data | Needs separate execution path for PO |
| 5 | Prices as integer minor units | Avoid float errors | Rationale text can confuse major/minor (RCA 4) |
| 6 | Real MCP stdio server | Standard tool interface | Extra process |
| 7 | Simulator uses fake LLM | Proves monitoring/fault handling without quota | Does not measure model quality |
| 8 | Gemini flash-lite as primary model | Only model with a complete valid evaluation | Free-tier daily quota |

### Model comparison (preliminary)
| Model | Runs | Task success | Strict pass | Latency | Tokens | Validity |
|---|---:|---:|---:|---:|---:|---|
| Gemini gemini-3.1-flash-lite (V2) | 100 | 97% | 87% | ~19.4 s (ordinary) | 690,670 | Complete |
| Ollama qwen3.5:4b (V2) | 6 (PROC-001/003/021 x2) | 33% | 33% | ~281 s | 176,092 | Small sample; all 4 failures were STEP_LIMIT (model replied every call) |
| Groq openai/gpt-oss-20b (V2) | 100 + 9 | - | - | - | - | Invalid: daily limit (RPD 100) exhausted in both runs |

Artifacts: Gemini 20261219T141510872479Z, Groq 20261219T152255413725Z and 20261219T172210069524Z, Ollama 20261219T173710364544Z.

Notes:
- Ollama and Gemini are not yet compared on the identical 3 cases: TODO extract Gemini PROC-001/003/021 from its artifact.
- Ollama's advantage: inference and data stay local (privacy). Cost: slow, weak tool use at 4B.
- Groq must be re-run when its daily limit resets, on a small case set.

### Cost per task
| Model | Tokens/run (observed) | Price per token | Cost per task |
|---|---:|---|---|
| Gemini | 690,670 / 100 runs = about 6,907 | TODO (official pricing page) | TODO |
| Ollama | 176,092 / 6 runs = about 29,349 | local (no API fee; hardware/time cost) | TODO electricity/time |

### Known limits
- Held-out run 1: 3/25 assessable, 22 lost to Gemini daily quota. Rerun pending.
- Simulator numbers use a fake LLM and do not describe model quality.
