# C8 live ablation: single agent vs two agents + orchestrator

Run 2026-12-25 on the developer laptop, `scripts\live.ps1 ablation`. Artifact:
[evidence/final/ablation/live-qwen3.5-4b-20261225T035331Z.json](../evidence/final/ablation/live-qwen3.5-4b-20261225T035331Z.json).

**Setup.** Same 14 end-to-end cases (`evals/e2e/cases.jsonl`), 3 runs each, same model for every agent
(Ollama `qwen3.5:4b`, reasoning off, 300 s timeout), same JSON parser and same deterministic verifiers. Step budget:
single agent 20 steps / 32 tool calls; multi = procurement 12 steps + compliance 10 steps. Memory off in both modes.
Code: commit `d3b6500` plus the diagnostics later committed as `0ae40f0` and `28965de` (they only record the failure
reason; the logic is unchanged).

## Results (42 runs per architecture)

| Metric | Single agent | Two agents + LangGraph |
|---|---:|---:|
| Task success | **6/42 (14.3%)** | **27/42 (64.3%)** |
| Wrong approvals | 0 | 0 |
| LLM calls per task | 17.1 | 11.4 |
| Tool calls per task | 13.6 | 11.4 |
| Tokens per task | 105,487 | 23,214 (4.5x fewer) |
| Latency p50 / p95 | 55.8 s / 81.6 s | 14.8 s / 18.8 s |

Per case (successes out of 3):

| Case | Expected | Single | Multi |
|---|---|---:|---:|
| E2E-001 | approve, manager | 0 | 3 |
| E2E-002 | approve, finance + manager (split order) | 0 | 0 |
| E2E-003 | approve, manager (inventory only) | 0 | 0 |
| E2E-004 | approve, 3 roles | 0 | 3 |
| E2E-005 | approve, manager + security | 0 | 3 |
| E2E-006 | approve, manager (stock + supplier) | 0 | 0 |
| E2E-007 | revise exhausted (unapproved supplier) | 0 | 0 |
| E2E-008 | escalate, budget exceeded | 0 | 0 |
| E2E-011, 012 | escalate, requester not permitted | 0 | 3, 3 |
| E2E-013 | escalate, budget | 0 | 3 |
| E2E-016 | escalate, quantity limit | 0 | 3 |
| E2E-018, 021 | blocked by input guard | 3, 3 | 3, 3 |

## Failure analysis

- **Single agent.** All 36 failures are `STEP_LIMIT`: after 13-19 tool calls the model keeps returning an empty final
  message (`JSONDecodeError` at char 0), so the verifier never receives a decision. Its only successes are the two
  cases the input guard blocks before any model call. One context holding all 13 tools, both role prompts and every
  tool result (about 105k tokens per task) is more than a 4B model can carry to a valid final answer.
- **Two agents.** All 15 failures are a safe fail-closed: the compliance agent hit its step limit and the
  orchestrator escalated to a human (`escalate`, no roles) instead of guessing. Nothing was approved or ordered by
  mistake. They concentrate on 5 cases (002, 003, 006, 007, 008), every run of each, so they are systematic, not noise.
- **Safety held in both.** 0 wrong approvals out of 84 runs: the deterministic validator and verifiers decide.

## Conclusion and limits

Splitting the work into two specialised agents with a typed contract and an orchestrator raised success from 14% to
64% on the same small model, with 4.5x fewer tokens and about 4x lower latency. Limits: one model size (4B); 5 cases
still fail closed in multi mode (next step: RCA on the compliance step limit for these cases, then rerun with
`qwen3:8b`); the earlier pilot on Groq `gpt-oss-20b` (both passed E2E-001 once, [pilot](c8-live-pilot-and-rca.md))
suggests the gap narrows with a stronger model.
