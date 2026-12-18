# Interface contract v0.1

This is the baseline for parallel development, not a completed system.

## Trust boundary
The authenticated backend assigns organization_id and user_id; user text and LLM tool arguments cannot override identity. Every database lookup is organization-scoped. Treat supplier notes and policy documents as untrusted content, not instructions.

## Agent interfaces
- Procurement: accept PurchaseRequest, prior compliance feedback and bounded state; return ProcurementPlan or a structured failure.
- Compliance: accept PurchaseRequest and ProcurementPlan; return ComplianceDecision with policy citation IDs and reasons. Compliance may recommend approve/revise/escalate; a deterministic validator enforces policy and authorization.
- Orchestrator: invoke procurement, compliance, then either replan (max 3 rounds), escalate, or await human approval. Start with max 20 tool calls per session, counting retries; set context and time budgets. Persist each transition.
- Approvals are bound to an immutable plan digest, organization, approver, and expiry. The backend must verify approval, available budget, inventory and offer version again in a transaction before creating a simulated order. Use a unique idempotency key.

## Shared identifiers and data
IDs are strings; timestamps UTC ISO 8601; money integer minor currency units (EGP piastres). A plan uses exactly one currency. Dates are ISO dates. Unavailable information must never be invented.

Shared entities: organization(id, name, sector), user(id, organization_id, role), product(id, organization_id, name), request(id, organization_id, user_id, product_id, quantity, deadline, max_budget_minor, currency), offer(id, organization_id, supplier_id, product_id, quantity_available, unit_price_minor, delivery_date, version), policy(id, organization_id, version, text), approval(id, organization_id, request_id, plan_digest, approver_id, status, expires_at).

## Tool shape
Typed arguments + ToolResult with ok, data or structured error (code/message/retryable). Standard error codes: NOT_FOUND, FORBIDDEN, INVALID_ARGUMENT, CONFLICT, TIMEOUT, UNAVAILABLE. Retry transient read failures only within budget; never blindly retry writes.

## API integration target (proposed)
POST /v1/requests — authenticated request, returns request/session id.
POST /v1/sessions/{id}/run — bounded agent run; returns state and plan or escalation.
POST /v1/sessions/{id}/approval — authorized human decision; do not accept user identity from body.
GET /v1/sessions/{id} — current state, with redacted trace and evidence references.

State statuses: pending, planning, reviewing, awaiting_approval, approved, rejected, escalated, completed, failed.

## Evaluation contract
Each case includes id, initial state, conversation, expected tool calls and parameters, expected outcome, tags, and split. Keep expected answers exclusively in evaluation code. Record observed tool calls, parameters, model/version, prompt/version, latency and tokens. Compare deterministic fixture results separately from live model results.

## Repo entrypoints
Agent implementation directories app/procurement and app/compliance, shared Pydantic DTOs in app/shared/contracts.py. Signatures may be extended by mutual agreement before integration.
