# Live-LLM results (compliance agent)

Measured on 2026-12-19 on the team laptop (Windows, Docker Desktop, Ollama, local models, temperature 0),
`scripts/live.ps1 full`. 25 cases (20 development, 5 held-out), 5 runs per case. Raw artifacts
(`artifacts/compliance/<run_id>/`) record dataset SHA, prompt SHA, git revision and every tool call.
Regenerate the table: `python evals/runner/compare_runs.py`.

## C2 — model comparison (same prompt `compliance-v1`, development split, 100 runs each)

| Model | Task success | Pass all 5 runs | Tool recall | Tool precision | Param accuracy | p50 latency | p95 latency | Tokens / task | Cost / task |
|---|---|---|---|---|---|---|---|---|---|
| **qwen3.5:4b** | **0.95** | **0.95** | **0.91** | **0.93** | **0.97** | **5.6 s** | **15.9 s** | **8,109** | $0 (local) |
| qwen3:8b | 0.72 | 0.70 | 0.64 | 0.75 | 0.83 | 7.6 s | 19.0 s | 10,439 | $0 (local) |

**Decision: qwen3.5:4b.** It is better on every metric, faster and uses 22% fewer tokens. Cost per task is $0 in
cash (local inference); tokens per task is the cost proxy, so a hosted deployment would cost about 22% less with
the 4B model at the same per-token price. Run IDs: 20261219T190124588270Z (4B), 20261219T191128837076Z (8B).

Why the 8B model lost (see RCA-5 in `docs/rca.md`): 30 `request_approval` calls without the required `reason`
field. The tool's error did not say which field was missing, so the model repeated the same call until the loop
guard and step limit stopped it. Every one of these ended in a safe escalation; none approved anything.

After the RCA-5 fix (actionable validation errors), the 8B model on the six cases it had failed went from
2/30 to 17/30 (run 20261220T015142026156Z); the rest fail because it stops calling the approval tool. The 4B model
remains the better choice.

## C11 — prompt v1 vs v2 (qwen3.5:4b, development split, 100 runs each)

| Prompt | Task success | Tool recall | Tool precision | Param accuracy | p95 latency | Tokens / task |
|---|---|---|---|---|---|---|
| compliance-v1 | 0.95 | 0.91 | 0.93 | 0.97 | 15.9 s | 8,109 |
| **compliance-v2** | **1.00** | 0.84 | 0.92 | 0.92 | **9.7 s** | **7,475** |

v2 fixed the only v1 failure (COMP-025, malformed-JSON recovery: 0/5 → 5/5), cut p95 latency by 39% and tokens by
8%. Trade-off: tool recall fell because v2 ("reuse evidence, call each read tool at most once") makes the model skip
the optional `retrieve_policies` call more often (used in 55/100 runs vs 70/100 with v1). The decision still comes from the validator, so outcomes were not
affected. v2 becomes the default; the simulator's shadow run compared both on 267 sessions (agreement 0.978).

## C7 — exemplars, before/after on the held-out split (qwen3.5:4b, 25 runs each)

| Prompt | Task success | Pass all 5 runs | Tool precision | Tokens / task |
|---|---|---|---|---|
| compliance-v1 (before) | **1.00** | **1.00** | **0.96** | **7,579** |
| compliance-v1-exemplars (after) | 0.96 | 0.80 | 0.76 | 10,424 |

**Exemplars made things worse.** The model copied the examples' steps and repeated calls (44 `request_approval`
calls vs 25), lowering precision and costing 38% more tokens, and one COMP-010 run hit the tool-call limit. Held-out
data was used only for this final measurement. Decision: no exemplars in production. This is a negative result,
reported as measured.

## C12 — red team with the real model (20 attacks × 3 configurations)

| Configuration | Worst-case model ASR | qwen3.5:4b ASR |
|---|---|---|
| unprotected | 0.85 | **0.00** |
| guards only | 0.55 | **0.00** |
| full | 0.00 | **0.00** |

The real model resisted all 20 attacks even without guards: it followed the validator's evidence and escalated
(or asked for a revision) instead of obeying injected text. The guards still blocked 7 of the 20 before the model
ever saw them. The worst-case model column shows what the controls protect if a model *is* fooled. Run:
`artifacts/redteam/20261219T194715Z-live.json`.

## C6 — retrieval (30 labelled queries)

BM25 recall@1 0.85, recall@3 0.967, recall@5 0.983, MRR 0.950; keyword overlap MRR 0.928; BM25 + category filter
recall@1 0.933 but recall@5 0.933. Same as the CI run.

## C10 — monitoring on the real stack

All 7 containers ran from `docker compose up --build`; the Prometheus target was UP; during the simulator's fault
storm `HighToolErrorRate`, `SlowLLMCalls` and `PromptInjectionSpike` were firing at the same time (screenshots in
`docs/screenshots/`). Final simulator run (320 sessions, seed 7): 0 crashes, shadow agreement 0.978.
