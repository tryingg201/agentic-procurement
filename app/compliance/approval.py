"""Human approval gate. The ONLY code path that may create a (simulated) purchase order.

Not an LLM tool. Called by the orchestrator/UI with an authenticated identity.
Every irreversible write re-checks, inside one transaction:
  plan digest, validator decision, all required approvals (approved, unexpired,
  bound to this digest), separation of duties, budget and offer versions.
"""
from __future__ import annotations

import json
import uuid
from typing import Literal

from app.compliance.rules import validate_plan
from app.compliance.tools import AuthContext, _error, load_validation_inputs, tenant_tx
from app.security.guards import redact
from app.shared.contracts import ProcurementPlan, PurchaseRequest, ToolResult


def _audit(conn, org, actor, action, request_id, detail):
    conn.execute("INSERT INTO audit_logs(organization_id,actor_id,action,request_id,detail) VALUES (%s,%s,%s,%s,%s)",
                 (org, actor, action, request_id, json.dumps(detail, default=str)))


def list_approvals(context: AuthContext, request_id: str, dsn: str | None = None) -> list[dict]:
    with tenant_tx(context.organization_id, dsn) as conn:
        return list(conn.execute("SELECT id, kind, required_role, status, plan_digest, total_minor, context, requested_by, "
                                 "approver_id, decision_reason, created_at, decided_at, expires_at FROM approvals "
                                 "WHERE request_id=%s ORDER BY created_at, id", (request_id,)).fetchall())


def decide(approver: AuthContext, approval_id: str, decision: Literal["approved", "rejected"], reason: str,
           dsn: str | None = None) -> ToolResult:
    """Record a human decision. Enforces role, limit, separation of duties and expiry."""
    if decision not in ("approved", "rejected"):
        return _error("INVALID_ARGUMENT", "Decision must be approved or rejected.")
    org = approver.organization_id
    with tenant_tx(org, dsn, read_only=False) as conn:
        a = conn.execute("SELECT * FROM approvals WHERE id=%s FOR UPDATE", (approval_id,)).fetchone()
        if not a:
            return _error("NOT_FOUND", "Approval not found in this organization.")
        u = conn.execute("SELECT * FROM users WHERE id=%s", (approver.user_id,)).fetchone()

        def deny(code, msg):
            _audit(conn, org, approver.user_id, "approval_denied", a["request_id"],
                   {"approval_id": approval_id, "code": code, "message": msg})
            return _error(code, msg)

        if a["status"] != "pending":
            return deny("CONFLICT", f"Approval is already {a['status']}.")
        expired = conn.execute("SELECT now() > %s AS e", (a["expires_at"],)).fetchone()["e"]
        if expired:
            conn.execute("UPDATE approvals SET status='expired', decided_at=now() WHERE id=%s", (approval_id,))
            _audit(conn, org, approver.user_id, "approval_expired", a["request_id"], {"approval_id": approval_id})
            return _error("CONFLICT", "Approval has expired; the plan must be re-approved.")
        if not u or not u["is_active"]:
            return deny("FORBIDDEN", "Approver is not an active user.")
        if u["id"] == a["requested_by"]:
            return deny("FORBIDDEN", "Separation of duties: requesters cannot approve their own purchase.")
        if u["role"] != a["required_role"]:
            return deny("FORBIDDEN", f"Approver role '{u['role']}' does not match required role '{a['required_role']}'.")
        if decision == "approved" and a["kind"] == "approval" and u["approval_limit_minor"] < a["total_minor"]:
            return deny("FORBIDDEN", "Amount exceeds the approver's approval limit.")
        conn.execute("UPDATE approvals SET status=%s, approver_id=%s, decision_reason=%s, decided_at=now() WHERE id=%s",
                     (decision, u["id"], redact(reason)[:500], approval_id))
        _audit(conn, org, approver.user_id, "approval_decided", a["request_id"],
               {"approval_id": approval_id, "decision": decision, "role": u["role"], "plan_digest": a["plan_digest"]})
        return ToolResult(ok=True, data={"approval_id": approval_id, "status": decision, "approver_id": u["id"]})


def execute_approved_order(context: AuthContext, request: PurchaseRequest, plan: ProcurementPlan,
                           idempotency_key: str, dsn: str | None = None) -> ToolResult:
    """Create the simulated purchase order only if every gate passes. Idempotent."""
    org = context.organization_id
    if (request.organization_id, request.user_id) != (context.organization_id, context.user_id):
        return _error("FORBIDDEN", "Request identity does not match the authenticated session.")
    with tenant_tx(org, dsn, read_only=False, timeout_ms=5000) as conn:
        existing = conn.execute("SELECT id, total_minor FROM purchase_orders WHERE organization_id=%s AND idempotency_key=%s",
                                (org, idempotency_key)).fetchone()
        if existing:
            return ToolResult(ok=True, data={"order_id": existing["id"], "idempotent_replay": True})

        def block(code, msg, **extra):
            _audit(conn, org, context.user_id, "order_blocked", request.request_id, {"code": code, "message": msg, **extra})
            return _error(code, msg)

        user, budget, policies, offers = load_validation_inputs(conn, org, context.user_id, request, plan)
        val = validate_plan(request, plan, user=user, budget=budget, policies=policies, offers=offers)
        if val.decision != "approve":
            return block("FORBIDDEN", f"Plan is not approvable (validator decision: {val.decision}).",
                         violations=[v.code for v in val.violations])
        rows = conn.execute("SELECT id, required_role, status, expires_at > now() AS valid FROM approvals "
                            "WHERE request_id=%s AND plan_digest=%s AND kind='approval'",
                            (request.request_id, val.plan_digest)).fetchall()
        approved = {r["required_role"]: r["id"] for r in rows if r["status"] == "approved" and r["valid"]}
        missing = [r for r in val.required_approval_roles if r not in approved]
        if missing:
            return block("FORBIDDEN", "Missing valid human approval for: " + ", ".join(missing),
                         plan_digest=val.plan_digest, missing_roles=missing)
        # Re-check live data under row locks (budget and quoted offers).
        b = conn.execute("SELECT id, total_minor, committed_minor FROM budgets WHERE id=%s FOR UPDATE", (budget["id"],)).fetchone()
        if val.total_minor > b["total_minor"] - b["committed_minor"]:
            return block("CONFLICT", "Budget changed; remaining budget no longer covers the plan.")
        for a in plan.allocations:
            if a.source == "supplier":
                o = conn.execute("SELECT version, unit_price_minor, quantity_available FROM supplier_offers "
                                 "WHERE organization_id=%s AND id=%s", (org, a.source_id)).fetchone()
                if not o or o["version"] != a.offer_version or o["unit_price_minor"] != a.unit_price_minor \
                        or o["quantity_available"] < a.quantity:
                    return block("CONFLICT", f"Offer {a.source_id} changed since approval; replan required.")
        order_id = "po-" + uuid.uuid4().hex[:12]
        primary_approval = approved[val.required_approval_roles[-1]]
        conn.execute("""INSERT INTO purchase_orders(organization_id,id,request_id,product_id,approval_id,plan_digest,
                                                   idempotency_key,total_minor,currency)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                     (org, order_id, request.request_id, request.product_id, primary_approval, val.plan_digest,
                      idempotency_key, val.total_minor, plan.currency))
        for i, a in enumerate(plan.allocations, 1):
            inv = a.source_id if a.source == "inventory" else None
            off = a.source_id if a.source == "supplier" else None
            conn.execute("""INSERT INTO purchase_order_lines(organization_id,order_id,line_no,product_id,inventory_id,offer_id,
                                                            offer_version,quantity,unit_price_minor,delivery_date)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                         (org, order_id, i, request.product_id, inv, off, a.offer_version, a.quantity,
                          a.unit_price_minor, a.delivery_date))
        conn.execute("UPDATE budgets SET committed_minor = committed_minor + %s WHERE id=%s", (val.total_minor, b["id"]))
        _audit(conn, org, context.user_id, "order_created", request.request_id,
               {"order_id": order_id, "plan_digest": val.plan_digest, "total_minor": val.total_minor,
                "approvals": approved})
        return ToolResult(ok=True, data={"order_id": order_id, "total_minor": val.total_minor,
                                         "plan_digest": val.plan_digest, "approvals": approved})
