# C5 Orchestration and C8 Multi-agent

## Pattern: supervisor graph with two specialist agents and a human gate (LangGraph)

`app/orchestrator/graph.py`

```
guard ──► procurement ──► compliance ──┬─ approve ──► human_approval (interrupt) ──► order ──► END
  │            ▲                       ├─ revise  ──► procurement   (max 3 replans, same-plan guard)
  ▼            └───────────────────────┘
 END  ◄── blocked / no feasible plan / escalate / failed safe
```

**Why this pattern.** The work has two different kinds of judgement: *finding* the cheapest feasible plan
(search, comparison, replanning) and *checking* it against money and permission rules. Splitting them gives
each agent a small tool set (5 tools each instead of 11), a short prompt, and a clear contract
(`ProcurementPlan` → `ComplianceDecision`). Compliance treats the plan as untrusted input. Fixed edges keep
the control flow deterministic; the LLMs decide only inside their node. Human approval is a graph
interrupt, not a tool, so no model can skip it.

**Tool selection.** Procurement: inventory, supplier search, offer confirmation, organization profile,
purchase history. Compliance: permissions, budget, policy search, deterministic validation, approval
request. Neither agent can place an order; only the `order` node can, through `execute_approved_order`.

**Limits and loop guards.** Per agent: step limit (12 procurement / 10 compliance), tool-call limit
(20 / 16), context budget (48k characters), identical-call loop guard, early fail-safe when the validator is
down. Graph: `recursion_limit` 30, at most 3 replans, and a same-plan-digest guard (RCA-1). Everything that
stops early ends in a safe escalation, never an approval.

**Context budget.** Each agent sees only its own request, the other agent's typed output and its own tool
results. Measured live (qwen3.5:4b): about 8k tokens per compliance task (`docs/results-live.md`).

## Persistent shared state

LangGraph's `PostgresSaver` checkpoints the graph state (request, conversation, plans, compliance decision,
replans, events, outcome) to the project database after every node, keyed by `thread_id` = request id. Both
agents read and write it; the UI resumes a thread after a human decides, even after a restart
(`test_state_persists_in_postgres`). Approvals and the audit log live in their own tables with row-level
security.

## Autonomy levels (chosen per request in the UI)

| Level | Agents do | Human does |
|---|---|---|
| `suggest` | plan + dry-run compliance (no approvals created) | reviews, then submits |
| `assisted` (default) | plan + compliance + approval requests | approvers decide; requester presses "Place order" |
| `auto` | same, and places the order when the last approval arrives | approvers decide |

Orders always need human approval at every level.

## C8 ablation: one agent with all tools vs two agents

`evals/runner/ablation.py` runs the same 14 end-to-end cases (`evals/e2e/cases.jsonl`: 6 approvals, 5
escalations, 1 impossible revision, 2 attacks) through:

- **single**: `app/orchestrator/single_agent.py`, one LLM loop with all 11 tools plus `propose_plan`, both
  system prompts, the same verifiers and guard;
- **multi**: the LangGraph orchestrator with the two agents.

Scripted models (pipeline check, CI gate): both 14/14. Live results: run
`powershell -ExecutionPolicy Bypass -File scripts\live.ps1 ablation` and record them here.

| Mode | Success | Wrong approvals | LLM calls / task | Tool calls / task | Tokens / task | p50 latency |
|---|---|---|---|---|---|---|
| single (live) | | | | | | |
| multi (live) | | | | | | |
