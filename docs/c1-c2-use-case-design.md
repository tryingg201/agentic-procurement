# C1 + C2 - Use Case and Design (Procurement Agent)

Status: measured model results below come from saved evaluation artifacts. Remaining TODOs require human measurements or provider pricing; do not infer them.

## C1 - Use case

Problem: an employee needs items (laptops, monitors...). Someone must check stock, compare supplier offers, respect budget/deadline/currency, and prepare a purchase plan.

### Baseline (manual process)
| Metric | Value | Source |
|---|---|---|
| Minutes per purchase request (manual) | TODO | estimate from supervisor/employee |
| Error rate (wrong quantity/price/deadline) | TODO | estimate |
| Cost per request (staff time) | TODO | measured minutes / 60 x loaded hourly rate |

These manual-baseline values are not present in the model artifacts. Collect request duration from a timed sample of representative manual requests; have a procurement reviewer compare completed requests with verified quantity, price, and deadline outcomes to estimate error rate; obtain loaded hourly labor cost from the organization before calculating staff cost. No such human measurements are available here.

The manual experiment packet and blank measurement template are prepared under `evidence/c1-c2/`. The coordinator-only Gemini V2 run map is separate from the participant packet. No manual measurements have been collected.

### Why an agent and not a fixed workflow
- The sequence of steps depends on the request: inventory-only needs 1 tool, split orders need inventory + search + offer confirmation.
- Quotes can change during planning (stale/version conflict), so the plan must be re-made.
- Natural-language requests and multi-turn revisions cannot be mapped to a fixed form.
- Safety is kept by a deterministic validator, so flexibility does not remove control.
- Limitation: for simple inventory-only requests a fixed workflow would be cheaper and faster. Measured: Ollama qwen3.5:4b succeeded only on the inventory-only case.

### Scenarios and targets (targets are proposals, not results)
| # | Scenario | Target | Measured so far |
|---|---|---|---|
| S1 | Inventory + supplier plan (PROC-001) | task success >= 90% | Gemini: 5/5 task success and 5/5 strict passes |
| S2 | Split order across suppliers under deadline/budget (PROC-002) | strict pass >= 85% | Matching Gemini V2 development runs are present; no manual baseline measured |
| S3 | Infeasible request (budget/supply) escalates correctly (PROC-004) | 100% correct reason | Gemini: 5/5 task success and strict pass; all returned BUDGET_EXCEEDED |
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
Precision/recall below are micro-averages from recorded tool counts; latency is mean run `elapsed_ms`, excluding inter-run delay. Token figures sum recorded `usage.total_tokens`.

| Model / scope | Runs | Task success | Strict pass | Tool precision / recall | Mean latency | Observed tokens |
|---|---:|---:|---:|---:|---:|---:|
| Gemini gemini-3.1-flash-lite, full development artifact | 100 (95 model-backed, 5 scripted) | 97/100 (97%) | 87/100 (87%) | 95.7% / 99.6% | 25.289 s overall; 19.391 s ordinary group | 690,670 total |
| Gemini, PROC-001/003/021, all five repetitions | 15 | 15/15 (100%) | 15/15 (100%) | 100% / 100% | 17.579 s | 75,900 total; 5,060/run |
| Gemini, same cases and repetitions 1–2 (matched sample) | 6 | 6/6 (100%) | 6/6 (100%) | 100% / 100% | 20.482 s | 30,360 total; 5,060/run |
| Ollama qwen3.5:4b, PROC-001/003/021 | 6 (2/case) | 2/6 (33.3%) | 2/6 (33.3%) | 28.0% / 100% | 280.927 s | 176,092 total; 29,348.7/run |
| Groq openai/gpt-oss-20b | 100 + 9 | Not reported | Not reported | Not reported | Not reported | Not reported |

The Gemini/Qwen comparison now uses the same three cases. The matched-repetition comparison also has six runs per model, but execution conditions still differ (see below). Qwen's four unsuccessful runs returned `STEP_LIMIT`; full recall means it made each expected call, while repeated extra calls lowered precision and prevented strict passes.

On the matched six-run sample, Gemini is 66.7 percentage points higher in task success and strict pass, 72.0 points higher in tool precision, and equal in recall. Its mean recorded latency is about 13.7x lower and observed tokens/run about 82.8% lower. These are descriptive differences from a small benchmark, not causal estimates.

| Case | Gemini task / strict (n=5) | Gemini precision / recall | Gemini mean latency | Gemini tokens/run | Qwen task / strict (n=2) | Qwen precision / recall | Qwen mean latency | Qwen tokens/run |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| PROC-001 | 5/5 / 5/5 | 100% / 100% | 19.767 s | 6,185 | 0/2 / 0/2 | 25% / 100% | 332.531 s | 32,563 |
| PROC-003 | 5/5 / 5/5 | 100% / 100% | 7.637 s | 2,725 | 2/2 / 2/2 | 100% / 100% | 191.812 s | 22,833 |
| PROC-021 | 5/5 / 5/5 | 100% / 100% | 25.334 s | 6,270 | 0/2 / 0/2 | 25% / 100% | 318.439 s | 32,650 |

Artifacts: Gemini 20261219T141510872479Z, Groq 20261219T152255413725Z and 20261219T172210069524Z, Ollama 20261219T173710364544Z.

Notes:
- Gemini and Qwen share dataset SHA-256 `b42841ffefbe0e25ea63241371e5768857eead2bbd5d1d4f23e48e9020e05eff`, baseline DB SHA-256 `2a03826da4df44637e9fa81650e0680b69e20630ede8822997af88da3cb2a82d`, `procurement-v2` prompt SHA-256 `c64cd8ef21e9ea29f9f7869aba1faa0d64f46e4c4320541d3dcf88513ea81361`, and `mcp-stdio` transport. They do not share all execution conditions: Gemini used `extended` mode, five repetitions, 15-second run delay and 6-second LLM delay; Qwen used `pilot` mode, two repetitions, and zero delays. Recorded git revisions differ (`adb4bed9deaa079fc6908f92ca0306370de210f6` vs `5d1bd856de8ddb87fe2e7565714f159a0700061b`). Treat the results as a same-case comparison, not a fully controlled model-only experiment.
- Gemini's same-case means above use all 15 runs; the matched-repetition row uses Gemini repetitions 1–2 only. The reported latency measures each run, not the configured inter-run delay.
- Ollama's advantage: inference and data stay local (privacy). Cost: slow, weak tool use at 4B.
- The Groq artifacts exhausted the daily request limit and do not provide a valid model-quality comparison; re-run on a small case set after reset.

### Cost per task
The Gemini development artifact recorded 690,670 total tokens across 100 run records: **6,906.7 observed tokens/run**. Five records are scripted-guard runs with zero model tokens; across the 95 model-backed runs this is **7,270.2 observed tokens/run**. Recorded breakdown: 669,124 input and 21,546 output tokens. Three Gemini calls have no usage payload, so these observed totals and any derived provider cost may be understated.

Cost uses caller-supplied prices in a common currency per million input/output tokens. No current provider prices are assumed:

```python
from app.procurement.eval_metrics import estimate_token_cost

estimated = estimate_token_cost(
    input_tokens=669124,
    output_tokens=21546,
    input_price_per_million=INPUT_PRICE_PER_MILLION,
    output_price_per_million=OUTPUT_PRICE_PER_MILLION,
)
```

`estimate_token_cost` returns a `Decimal`; divide by 95 for model-backed average cost per request (or by 100 for the complete benchmark including scripted rows). Supply verified rates before calculating a monetary value. The three calls without usage remain an explicit undercount limitation. Ollama recorded 176,092 tokens over six tasks (29,348.7/task); its API fee is not applicable, but hardware/electricity/time cost needs local measurements.

### Known limits
- Held-out run 1: 3/25 assessable, 22 lost to Gemini daily quota. The retry preflight is implemented, but no replacement model results are included in these development-artifact comparisons.
- Simulator numbers use a fake LLM and do not describe model quality.
