# C6 Memory: retrieval choice, write policy, expiry, citations

## Two kinds of memory

| Memory | What it holds | Where | Retrieval |
|---|---|---|---|
| Organization knowledge | Procurement policies (machine rule + text) | `procurement_policies` | BM25 tool `retrieve_policies`, measured below |
| User history | Each requester's verified outcomes (decisions, violation codes, approval results) | `user_memory` (`data/compliance/005_user_memory.sql`) | Read-only tool `recall_user_history`, newest first, structured summary |

## Retrieval choice (measured)

30 labelled policy queries (`evals/compliance/retrieval_queries.jsonl`), `python evals/runner/retrieval_eval.py`:

| Method | recall@1 | recall@3 | recall@5 | MRR |
|---|---:|---:|---:|---:|
| keyword overlap | | | 0.983 | 0.928 |
| **BM25 (chosen)** | 0.850 | 0.967 | **0.983** | **0.950** |
| BM25 + forced category | 0.933 | 0.933 | 0.933 | 1.000 |

No vector store: the corpus is small and structured. CI fails if BM25 recall@5 drops below 0.95. User history is
filtered by user and recency, not ranked, because it is a short per-user list.

## Write policy (`app/memory/store.py`)

- **Who writes:** only the trusted backend (the LangGraph orchestrator) after a verified outcome: the compliance
  decision (validator-checked) and the human approval result. There is **no LLM write tool**, so a prompt injection
  cannot plant a memory.
- **What is written:** whitelisted structured fields only (`decision`, `violation_codes`, `required_approval_roles`,
  `total_minor`, `product_id`, `quantity`, `policy_ids`; for approvals `role`, `decision`). Free text (request notes,
  conversation, model reasons) is never stored, so PII and injected instructions cannot persist; values pass the PII
  and secret redactor as a second layer.
- **Size:** at most 50 entries per user; the oldest are pruned on each write. Writes are idempotent (an identical
  entry for the same request is not duplicated when a graph node re-runs).
- **Failure:** a memory write error is logged and never changes the request outcome.

## Expiry policy

- `expires_at = created_at + 90 days` for every entry (database `CHECK`).
- Expired entries are never returned (`expires_at > now()` in every read) and are deleted on every write and by
  `python -m app.memory.store purge` (daily job).
- Right to erasure: the UI tab "My history" shows the user's entries, their expiry date, and a "Forget my history"
  button (`forget_user`).

## Isolation

`FORCE ROW LEVEL SECURITY` on `(organization_id, user_id)` under the NOLOGIN app role: a manager in the same
organization, or the same user id in another tenant, sees nothing and cannot write another user's entries.

## How the agent uses it

The compliance agent may call `recall_user_history` for context (for example, repeated budget escalations) and cite
it in reasons; the deterministic validator still decides. Memory is off in evaluations that must stay comparable
(`ablation.py`, `eval_runner.py`), so earlier measured numbers are unaffected.

## Citations

Every decision cites the policy IDs it applied (`policy_ids`); the verifier rejects citations not present in the
validator's or retrieval's evidence (`verify_decision`). Memory summaries carry the source request id of each entry.

## Evidence

`tests/compliance/test_memory.py` (9 tests): structured-only write policy, unknown kind refused, per-user and
cross-tenant isolation (read and write), expiry hidden and purged, 90-day TTL and 50-entry cap, idempotent writes,
erasure of one user only, read-only tool off by default, orchestrator writes a verified outcome.
