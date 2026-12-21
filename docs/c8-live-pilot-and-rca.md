# C8 live pilot and additional C11 root cause analysis

Evidence is committed on submission-final at 8d98ed1. The two JSON artifacts are under evidence/final/ablation: 20261220T234259Z.json (single) and 20261220T234826Z.json (multi).

## Results

Groq openai/gpt-oss-20b, E2E-001, one run per architecture, isolated procurement_ablation database, low reasoning effort, 30-second delay per model call (operator-reported settings).

| Metric | Single | Multi |
|---|---:|---:|
| Correct outcome | approve / manager | approve / manager |
| Successful trials | 1/1 | 1/1 |
| Wrong approvals | 0 | 0 |
| LLM calls | 9 | 10 |
| Tool calls | 7 | 8 |
| Tokens | 22534 | 14698 |
| End-to-end latency (ms) | 274030 | 305638 |

Multi used 34.77% fewer tokens in this case only. Latency includes intentional throttling; no general superiority or statistically reliable success rate can be inferred. Full repeated live evaluation remains outstanding. Artifacts have null git_revision and precede the adapter refactor; the final refactored adapter has not been live-retested.

## RCA

1. Shared demo database state confounded E2E-001: scripted trials escalated on shared data but passed on freshly seeded isolated data. The exact causal database field was not established. Preserve demo data and use separate evaluation databases.
2. Groq HTTP 400 tool_use_failed identified propose_plan schema violations: missing request_id, organization_id, total_minor and rationale; unexpected deadline and total_cost_minor. The single-agent prompt had omitted the original JSON example. Add a generic schema example without weakening validation.
3. After the prompt change, HTTP 429 TPM exhaustion prevented completion. A 30-second inter-call delay enabled both successful pilots. This is a configurable mitigation, not a guarantee against quota exhaustion.
4. Regression exposed a frozen adapter source hash mismatch and demo purchase history contaminating a fixture test. Restore the original adapter, isolate throttling in ablation_llm.py, and use a separately seeded procurement_regression database. Operator-reported final pytest result: 145 passed, 53 subtests passed, zero failures or skips, 79.70 seconds. No new live trial was performed after refactoring.

Temporary raw provider diagnostic logging was not retained in the final change. Existing adapter error-body handling remains a separate security review item. Do not treat this pilot as fulfillment of the full repeated live ablation requirement.
