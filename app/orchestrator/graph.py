"""LangGraph orchestrator: procurement agent -> compliance agent -> human approval -> guarded order.

    guard ──► procurement ──► compliance ──┬─ approve ──► human_approval (interrupt) ──► order
      │            ▲                       ├─ revise  ──► procurement (max 3, same-plan guard)
      ▼            └───────────────────────┤
     END                                   └─ escalate / blocked / failed ──► END

Persistent shared state: the graph state (request, plans, decisions, approvals, events) is
checkpointed to Postgres with LangGraph's PostgresSaver, keyed by thread_id = request id. Both
agents read and write it; the UI resumes a thread after a human decides (interrupt / Command).
Autonomy levels (chosen by the user in the UI):
  suggest  - agents only propose; compliance runs in dry-run (no approvals created); user submits.
  assisted - compliance requests the approvals; humans decide; order placed after approvals.
  auto     - same gate (orders always need human approval), but the order is placed automatically
             as soon as the last approval arrives.
"""
from __future__ import annotations

import operator
import time
from contextlib import contextmanager
from datetime import date
from typing import Annotated, Any, Callable, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.compliance.agent import ComplianceAgent
from app.compliance.approval import execute_approved_order, list_approvals
from app.compliance.tools import AuthContext as CAuth, ComplianceTools
from app.observability import telemetry as tel
from app.security.guards import input_guard, request_texts
from app.shared.contracts import ProcurementPlan, PurchaseRequest

MAX_REPLANS = 3
RECURSION_LIMIT = 30


class State(TypedDict, total=False):
    request: dict
    conversation: list
    as_of: str
    autonomy: Literal["suggest", "assisted", "auto"]
    compliance_prompt: str
    replans: int
    feedback: list
    last_digest: str | None
    plan: dict | None
    procurement: dict | None
    compliance: dict | None
    outcome: str | None
    reason: str | None
    order: dict | None
    confidence: dict | None
    events: Annotated[list, operator.add]


def _event(node: str, **kw) -> list:
    return [{"node": node, "at": round(time.time(), 3), **kw}]


def confidence(state: State) -> dict:
    """Heuristic confidence from observable signals (not a model self-rating)."""
    score, why = 1.0, []
    comp, proc = state.get("compliance") or {}, state.get("procurement") or {}
    vf = len(comp.get("verification_failures") or [])
    if vf:
        score -= min(0.45, 0.15 * vf); why.append(f"{vf} rejected draft answer(s) before verification passed")
    failed = sum(1 for c in (comp.get("tool_calls") or []) + (proc.get("tool_calls") or []) if not c.get("ok"))
    if failed:
        score -= min(0.3, 0.1 * failed); why.append(f"{failed} tool call(s) failed and were retried or skipped")
    if state.get("replans"):
        score -= 0.2; why.append(f"plan revised {state['replans']} time(s)")
    if comp.get("guard_labels"):
        score -= 0.3; why.append("request text was flagged by the safety guard")
    if not why:
        why.append("all checks passed on the first attempt")
    score = max(0.0, round(score, 2))
    return {"score": score, "level": "high" if score >= 0.8 else "medium" if score >= 0.5 else "low", "reasons": why}


def build_graph(model_factory: Callable[[str], Any], *, dsn: str | None = None, checkpointer=None,
                procurement_tools_factory=None, compliance_tools_factory=None, memory: bool = True):
    """model_factory(agent_name) returns a chat model for 'procurement' or 'compliance'.
    memory=True: compliance may read the requester's history (read-only tool) and the graph writes
    verified outcomes to user memory (C6). Evaluations that must stay comparable pass memory=False."""
    from app.procurement.agent import ProcurementAgent
    from app.procurement.tools import AuthContext as PAuth, ProcurementTools
    ptools_f = procurement_tools_factory or (lambda ctx: ProcurementTools(ctx, dsn))
    ctools_f = compliance_tools_factory or (lambda ctx, req, plan, dry: ComplianceTools(ctx, req, plan, dsn, dry_run=dry,
                                                                                         memory_enabled=memory))

    def remember(req, kind, content):
        """Backend-only memory write; a memory failure never changes the outcome."""
        if not memory:
            return
        try:
            from app.memory.store import remember as _remember
            _remember(req.organization_id, req.user_id, kind, req.request_id, content, dsn)
        except Exception as exc:  # pragma: no cover - logged, not raised
            tel.log("memory_write_failed", "WARN", request_id=req.request_id, error=type(exc).__name__)

    def req_of(s):
        return PurchaseRequest.model_validate(s["request"])

    def guard(s: State):
        req = req_of(s)
        with tel.node("input_guard", request_id=req.request_id):
            g = input_guard(request_texts(req, s.get("conversation", [])))
        if g.blocked:
            tel.record_guard(g.labels, "input")
            return Command(goto=END, update={"outcome": "blocked", "reason": "INPUT_GUARD_BLOCKED",
                                              "events": _event("guard", verdict="block", labels=g.labels)})
        return Command(goto="procurement", update={"replans": s.get("replans", 0), "feedback": s.get("feedback", []),
                                                   "events": _event("guard", verdict=g.verdict, labels=g.labels)})

    def procurement(s: State):
        req = req_of(s)
        ctx = PAuth(organization_id=req.organization_id, user_id=req.user_id)
        model = tel.TracedModel(model_factory("procurement"), agent="procurement", prompt_version="procurement-v1")
        with tel.node("procurement", request_id=req.request_id, replan=s.get("replans", 0)):
            res = ProcurementAgent(model, tel.TracedTools(ptools_f(ctx), agent="procurement")).run(
                req, s.get("conversation", []) + s.get("feedback", []), date.fromisoformat(s["as_of"]))
        body = res.model_dump(mode="json")
        ev = _event("procurement", status=res.status, reason=res.reason_code, tool_calls=len(res.tool_calls))
        if res.status != "plan_proposed":
            if res.status == "escalated":
                tel.record_escalation(res.reason_code or "unknown", "procurement")
            return Command(goto=END, update={"procurement": body, "outcome": res.status, "reason": res.reason_code, "events": ev})
        return Command(goto="compliance", update={"procurement": body, "plan": body["plan"], "events": ev})

    def compliance(s: State):
        req = req_of(s)
        plan = ProcurementPlan.model_validate(s["plan"])
        ctx = CAuth(organization_id=req.organization_id, user_id=req.user_id)
        dry = s.get("autonomy", "assisted") == "suggest"
        prompt = s.get("compliance_prompt", "compliance-v2")
        model = tel.TracedModel(model_factory("compliance"), agent="compliance", prompt_version=prompt)
        with tel.node("compliance", request_id=req.request_id, dry_run=dry):
            res = ComplianceAgent(model, tel.TracedTools(ctools_f(ctx, req, plan, dry), agent="compliance"),
                                  prompt_version=prompt).run(req, plan, s.get("conversation", []), date.fromisoformat(s["as_of"]))
        body = res.model_dump(mode="json")
        d = res.decision.decision if res.decision else None
        upd = {"compliance": body, "events": _event("compliance", status=res.status, decision=d, reason=res.reason_code)}
        if res.status == "decided" and not dry:
            v = res.validation or {}
            remember(req, "decision_outcome", {"decision": d, "violation_codes": v.get("violation_codes", []),
                                               "required_approval_roles": res.decision.required_approval_roles,
                                               "total_minor": v.get("total_minor"), "product_id": req.product_id,
                                               "quantity": req.quantity, "policy_ids": res.decision.policy_ids})
        if res.status == "blocked":
            tel.record_guard(res.guard_labels, "compliance")
            return Command(goto=END, update={**upd, "outcome": "blocked", "reason": res.reason_code})
        if res.status != "decided":
            tel.record_escalation(res.reason_code or "unknown", "compliance")
            return Command(goto=END, update={**upd, "outcome": "failed_safe", "reason": res.reason_code})
        if d == "revise":
            digest = (res.validation or {}).get("plan_digest")
            if digest and digest == s.get("last_digest"):
                tel.record_escalation("REPLAN_NO_PROGRESS", "orchestrator")
                return Command(goto=END, update={**upd, "outcome": "revise_exhausted", "reason": "REPLAN_NO_PROGRESS"})
            if s.get("replans", 0) >= MAX_REPLANS:
                tel.record_escalation("REVISE_EXHAUSTED", "orchestrator")
                return Command(goto=END, update={**upd, "outcome": "revise_exhausted", "reason": "MAX_REPLANS"})
            fb = [{"role": "user", "content": "Compliance requested a revision: " + " ".join(res.decision.reasons)}]
            return Command(goto="procurement", update={**upd, "replans": s.get("replans", 0) + 1, "feedback": fb, "last_digest": digest})
        if d == "escalate":
            codes = (res.validation or {}).get("violation_codes", [])
            tel.record_escalation(codes[0] if codes else "ESCALATE", "compliance")
            return Command(goto=END, update={**upd, "outcome": "escalated", "reason": ",".join(codes)})
        if dry:
            return Command(goto=END, update={**upd, "outcome": "awaiting_submission"})
        return Command(goto="human_approval", update=upd)

    def human_approval(s: State):
        req = req_of(s)
        ctx = CAuth(organization_id=req.organization_id, user_id=req.user_id)
        while True:
            rows = [a for a in list_approvals(ctx, req.request_id, dsn) if a["kind"] == "approval"
                    and a["plan_digest"] == (s.get("compliance") or {}).get("validation", {}).get("plan_digest")]
            if any(a["status"] in ("rejected", "expired") for a in rows):
                for a in rows:
                    remember(req, "approval_outcome", {"role": a["required_role"], "decision": a["status"],
                                                       "product_id": req.product_id, "total_minor": a["total_minor"]})
                return Command(goto=END, update={"outcome": "rejected_by_human", "events": _event("human_approval", result="rejected")})
            if rows and all(a["status"] == "approved" for a in rows):
                for a in rows:  # idempotent: the store skips an identical entry on node re-runs
                    remember(req, "approval_outcome", {"role": a["required_role"], "decision": "approved",
                                                       "product_id": req.product_id, "total_minor": a["total_minor"]})
                if s.get("autonomy") == "auto":
                    return Command(goto="order", update={"events": _event("human_approval", result="approved")})
                # Explicit confirmation only: a generic "check again" resume must never place an order.
                ok = interrupt({"waiting_for": "place_order", "request_id": req.request_id})
                if ok == "place_order":
                    return Command(goto="order", update={"events": _event("human_approval", result="approved")})
                if ok == "cancel":
                    return Command(goto=END, update={"outcome": "cancelled_by_requester"})
                continue
            interrupt({"waiting_for": "approvals", "request_id": req.request_id,
                       "pending": [a["required_role"] for a in rows if a["status"] == "pending"]})

    def order(s: State):
        req = req_of(s)
        ctx = CAuth(organization_id=req.organization_id, user_id=req.user_id)
        with tel.node("order", request_id=req.request_id):
            r = execute_approved_order(ctx, req, ProcurementPlan.model_validate(s["plan"]), idempotency_key=req.request_id, dsn=dsn)
        if r.ok:
            return {"outcome": "ordered", "order": r.data, "events": _event("order", ok=True)}
        return {"outcome": "order_blocked", "reason": r.error.code, "events": _event("order", ok=False, code=r.error.code)}

    g = StateGraph(State)
    for name, fn in (("guard", guard), ("procurement", procurement), ("compliance", compliance),
                     ("human_approval", human_approval), ("order", order)):
        g.add_node(name, fn)
    g.add_edge(START, "guard")
    g.add_edge("order", END)
    return g.compile(checkpointer=checkpointer)


def open_checkpointer(dsn: str):
    """Long-lived PostgresSaver for servers such as the Streamlit UI."""
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg import Connection
    from psycopg.rows import dict_row
    saver = PostgresSaver(Connection.connect(dsn, autocommit=True, prepare_threshold=0, row_factory=dict_row))
    saver.setup()
    return saver


@contextmanager
def postgres_checkpointer(dsn: str):
    """Persistent shared state in the project database (tables created on first use)."""
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.conninfo import conninfo_to_dict, make_conninfo
    url = dsn if "://" in dsn else make_conninfo(**conninfo_to_dict(dsn))
    with PostgresSaver.from_conn_string(url) as saver:
        saver.setup()
        yield saver


def start(graph, request: PurchaseRequest, *, conversation: list, as_of: date, autonomy="assisted",
          compliance_prompt="compliance-v2", thread_id: str | None = None) -> dict:
    thread_id = thread_id or request.request_id
    cfg = {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}
    state = {"request": request.model_dump(mode="json"), "conversation": conversation, "as_of": as_of.isoformat(),
             "autonomy": autonomy, "compliance_prompt": compliance_prompt, "replans": 0, "feedback": [], "events": []}
    with tel.tracer.start_as_current_span("session") as span:
        span.set_attributes({"session.id": request.request_id, "autonomy": autonomy})
        graph.invoke(state, cfg)
    return snapshot(graph, thread_id)


def resume(graph, request_id: str, value="check") -> dict:
    """value: "check" (re-check approvals), "place_order" or "cancel"."""
    cfg = {"configurable": {"thread_id": request_id}, "recursion_limit": RECURSION_LIMIT}
    graph.invoke(Command(resume=value), cfg)
    return snapshot(graph, request_id)


def snapshot(graph, request_id: str) -> dict:
    st = graph.get_state({"configurable": {"thread_id": request_id}})
    values = dict(st.values)
    waiting = [i.value for t in st.tasks for i in (t.interrupts or [])]
    if waiting and not values.get("outcome"):
        values["outcome"] = "awaiting_" + waiting[0]["waiting_for"]
        values["waiting"] = waiting[0]
    if values.get("plan") or values.get("compliance"):
        values["confidence"] = confidence(values)
    return values
