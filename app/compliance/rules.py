"""Deterministic compliance rules. Pure functions: no database, no LLM.

The LLM may explain and recommend, but this module decides. The decision is
derived only from machine-checkable policy rules (procurement_policies.rule),
never from free-text policy bodies, which are treated as untrusted content.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from app.shared.contracts import ProcurementPlan, PurchaseRequest

# Escalation role used when a blocking violation has no rule-specific target.
DEFAULT_ESCALATION_ROLE = "finance_director"
ROLE_ORDER = ["manager", "security_officer", "finance_director"]


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def plan_digest(plan: ProcurementPlan) -> str:
    """Immutable identity of a plan; approvals are bound to this exact digest."""
    return hashlib.sha256(canonical(plan.model_dump(mode="json")).encode("utf-8")).hexdigest()


@dataclass
class Violation:
    code: str
    policy_id: str | None
    severity: str  # "blocking" -> escalate, "revisable" -> procurement can replan
    message: str
    escalate_to: str | None = None

    def as_dict(self):
        return {"code": self.code, "policy_id": self.policy_id, "severity": self.severity,
                "message": self.message, "escalate_to": self.escalate_to}


@dataclass
class Validation:
    decision: str
    violations: list[Violation] = field(default_factory=list)
    required_approval_roles: list[str] = field(default_factory=list)
    policy_ids: list[str] = field(default_factory=list)
    total_minor: int = 0
    budget_available_minor: int | None = None
    plan_digest: str = ""

    def as_dict(self):
        return {"decision": self.decision,
                "violations": [v.as_dict() for v in self.violations],
                "violation_codes": [v.code for v in self.violations],
                "required_approval_roles": self.required_approval_roles,
                "policy_ids": self.policy_ids,
                "total_minor": self.total_minor,
                "budget_available_minor": self.budget_available_minor,
                "plan_digest": self.plan_digest}


def _sort_roles(roles):
    return sorted(set(roles), key=lambda r: (ROLE_ORDER.index(r) if r in ROLE_ORDER else 99, r))


def validate_plan(request: PurchaseRequest, plan: ProcurementPlan, *, user: dict | None,
                  budget: dict | None, policies: list[dict], offers: dict[str, dict]) -> Validation:
    """Evaluate a procurement plan against active, approved policy rules.

    user: users row of the authenticated requester (None if unknown).
    budget: budgets row for the requester's department and period (None if missing).
    policies: active procurement_policies rows (with parsed `rule`).
    offers: offer_id -> supplier_offers row (supplier_id, product_id, ...).
    """
    v: list[Violation] = []
    applied: list[str] = []
    roles: list[str] = []
    total = sum(a.quantity * a.unit_price_minor for a in plan.allocations)

    # Integrity checks that do not depend on policy text.
    if (plan.request_id, plan.organization_id) != (request.request_id, request.organization_id):
        v.append(Violation("PLAN_IDENTITY_MISMATCH", None, "blocking", "Plan does not belong to this request."))
    if plan.currency != request.currency:
        v.append(Violation("CURRENCY_MISMATCH", None, "blocking", "Plan currency differs from request currency."))
    if total != plan.total_minor:
        v.append(Violation("PLAN_TOTAL_INCONSISTENT", None, "blocking", "Plan total does not equal the sum of its lines."))
    if sum(a.quantity for a in plan.allocations) != request.quantity:
        v.append(Violation("PLAN_QUANTITY_MISMATCH", None, "blocking", "Plan quantity differs from requested quantity."))
    if total > request.max_budget_minor:
        v.append(Violation("REQUEST_BUDGET_EXCEEDED", None, "revisable", "Plan exceeds the request's own budget."))
    suppliers = set()
    for a in plan.allocations:
        if a.source == "supplier":
            offer = offers.get(a.source_id)
            if offer is None or offer.get("product_id") != request.product_id:
                v.append(Violation("UNKNOWN_OFFER", None, "blocking", f"Offer {a.source_id} is not a known offer for this product."))
            else:
                suppliers.add(offer["supplier_id"])

    by_type: dict[str, list[dict]] = {}
    for p in policies:
        by_type.setdefault(p["rule"].get("type", "guidance"), []).append(p)

    for p in by_type.get("requester_eligibility", []):
        applied.append(p["id"])
        if user is None or not user.get("is_active") or not user.get("can_request"):
            v.append(Violation("REQUESTER_NOT_PERMITTED", p["id"], "blocking",
                               "Requester is not allowed to raise purchase requests.",
                               p["rule"].get("escalate_to", "manager")))

    for p in by_type.get("budget_cap", []):
        applied.append(p["id"])
        if budget is None:
            v.append(Violation("BUDGET_NOT_FOUND", p["id"], "blocking", "No budget exists for this department and period.",
                               p["rule"].get("escalate_to", DEFAULT_ESCALATION_ROLE)))
        elif budget["currency"] != plan.currency:
            v.append(Violation("CURRENCY_MISMATCH", p["id"], "blocking", "Budget currency differs from plan currency."))
        elif total > budget["total_minor"] - budget["committed_minor"]:
            v.append(Violation("BUDGET_EXCEEDED", p["id"], "blocking", "Plan total exceeds the department's remaining budget.",
                               p["rule"].get("escalate_to", DEFAULT_ESCALATION_ROLE)))

    for p in by_type.get("approved_suppliers", []):
        applied.append(p["id"])
        allowed = set(p["rule"].get("supplier_ids", []))
        for s in sorted(suppliers - allowed):
            v.append(Violation("SUPPLIER_NOT_APPROVED", p["id"], "revisable", f"Supplier {s} is not on the approved list."))

    for p in by_type.get("max_suppliers", []):
        applied.append(p["id"])
        if len(suppliers) > int(p["rule"]["max"]):
            v.append(Violation("TOO_MANY_SUPPLIERS", p["id"], "revisable",
                               f"Plan uses {len(suppliers)} suppliers; the limit is {p['rule']['max']}."))

    for p in by_type.get("max_quantity", []):
        if p["rule"].get("product_id") == request.product_id:
            applied.append(p["id"])
            if request.quantity > int(p["rule"]["max_quantity"]):
                v.append(Violation("QUANTITY_LIMIT_EXCEEDED", p["id"], "blocking",
                                   f"Requested quantity exceeds the per-request limit of {p['rule']['max_quantity']}.",
                                   p["rule"].get("escalate_to", DEFAULT_ESCALATION_ROLE)))

    blocking = [x for x in v if x.severity == "blocking"]
    revisable = [x for x in v if x.severity == "revisable"]
    if blocking:
        decision = "escalate"
        roles = [x.escalate_to or DEFAULT_ESCALATION_ROLE for x in blocking]
    elif revisable:
        decision = "revise"
        roles = []
    else:
        decision = "approve"
        for p in by_type.get("approval_threshold", []):
            if total >= int(p["rule"]["min_total_minor"]):
                applied.append(p["id"])
                roles.append(p["rule"]["role"])
        for p in by_type.get("restricted_product", []):
            if request.product_id in p["rule"].get("product_ids", []):
                applied.append(p["id"])
                roles.append(p["rule"]["role"])
        if not roles:
            # Every irreversible order needs at least one human approval.
            roles = ["manager"]

    cited = sorted({x.policy_id for x in v if x.policy_id} | set(applied))
    available = None if budget is None else budget["total_minor"] - budget["committed_minor"]
    return Validation(decision=decision, violations=v, required_approval_roles=_sort_roles(roles),
                      policy_ids=cited, total_minor=total, budget_available_minor=available,
                      plan_digest=plan_digest(plan))
