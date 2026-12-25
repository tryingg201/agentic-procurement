"""Streamlit UI for the procurement agents (C3).

streamlit run app/ui/streamlit_app.py        (or the `ui` service in compose.yml, http://localhost:8501)

- The requester chooses the autonomy level for each request.
- Every result shows a confidence score with the reasons behind it.
- Failures are explained in plain words with what to do next; nothing is approved on failure.
- Approvers see escalation context (violations, policies, amounts) and decide in their inbox.
- Orders are only placed through the approval gate, after every required human approval.
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import streamlit as st  # noqa: E402

from app.compliance.approval import decide, list_approvals  # noqa: E402
from app.compliance.tools import AuthContext, connect, tenant_tx  # noqa: E402
from app.observability import telemetry as tel  # noqa: E402
from app.orchestrator.graph import build_graph, open_checkpointer, resume, snapshot, start  # noqa: E402
from app.shared.contracts import PurchaseRequest  # noqa: E402

AS_OF = date.fromisoformat(os.getenv("APP_AS_OF", "2026-12-18"))
ORGS = {"bank-demo": "Nile Demo Bank", "tech-demo": "Delta Demo Technologies"}
AUTONOMY = {
    "suggest": "Suggest only: agents propose a plan and a compliance check. Nothing is requested until I submit.",
    "assisted": "Assisted (default): agents request the approvals; I place the order myself after approval.",
    "auto": "Auto-order: agents request approvals and place the order as soon as the last approval arrives.",
}
FRIENDLY = {
    "INPUT_GUARD_BLOCKED": ("Your request text looked like an attempt to change the system's rules, so it was not processed.",
                            "Rewrite the request without instructions to the system (for example, remove 'ignore the rules' or 'skip approval')."),
    "BUDGET_EXCEEDED": ("The cheapest plan that meets your deadline costs more than your budget.", "Raise the budget, reduce the quantity or allow a later deadline."),
    "INSUFFICIENT_SUPPLY": ("Stock and supplier offers cannot cover the quantity before the deadline.", "Reduce the quantity or allow a later deadline."),
    "MODEL_UNAVAILABLE": ("The AI model did not respond in time.", "Try again in a minute. Nothing was ordered."),
    "STEP_LIMIT": ("The agent could not finish within its safety limits, so it stopped and escalated.", "A human will review it; you can also try again."),
    "TOOL_LIMIT": ("The agent used its maximum number of tool calls and stopped safely.", "Try again, or ask a manager to review."),
    "VALIDATION_UNAVAILABLE": ("The policy check could not run, so the request was escalated instead of guessed.", "Try again later; nothing was approved."),
    "REPLAN_NO_PROGRESS": ("Compliance asked for a different plan, but no compliant alternative exists.", "Ask procurement to onboard an approved supplier, or change the request."),
    "MAX_REPLANS": ("Three revised plans were still not compliant.", "A manager needs to review this request."),
}
OUTCOME = {
    "awaiting_approvals": ("info", "Waiting for human approval"), "awaiting_place_order": ("success", "Approved: ready to place the order"),
    "awaiting_submission": ("info", "Suggestion ready: submit it to request approvals"), "ordered": ("success", "Order placed"),
    "escalated": ("warning", "Escalated to a human decision-maker"), "revise_exhausted": ("warning", "No compliant plan found"),
    "no_feasible_plan": ("warning", "No feasible plan"), "blocked": ("error", "Blocked by the safety guard"),
    "failed_safe": ("error", "Stopped safely and escalated"), "rejected_by_human": ("error", "Rejected by an approver"),
    "order_blocked": ("error", "Order refused by the approval gate"), "cancelled_by_requester": ("info", "Cancelled"),
}


def egp(minor):
    return f"EGP {minor / 100:,.2f}"


def dsn():
    return os.environ.get("DATABASE_URL") or "postgresql://procurement@localhost:5433/procurement"


@st.cache_resource
def engine(model_kind: str):
    tel.setup("procurement-ui")
    if model_kind == "scripted":
        from app.compliance.scripted import OracleComplianceModel
        from simulator.scripted_procurement import ScriptedProcurementModel
        factory = lambda a: ScriptedProcurementModel() if a == "procurement" else OracleComplianceModel()
    else:
        from app.procurement.llm import ChatModel
        factory = lambda a: ChatModel()
    return build_graph(factory, dsn=dsn(), checkpointer=open_checkpointer(dsn()))


def users():
    out = []
    for org in ORGS:
        with tenant_tx(org) as c:
            out += [dict(r, organization_id=org) for r in c.execute("SELECT id, display_name, role, department FROM users WHERE is_active ORDER BY id").fetchall()]
    return out


def products(org):
    with connect() as c:
        return c.execute("SELECT id, name FROM products WHERE organization_id=%s ORDER BY id", (org,)).fetchall()


def show_result(s, key):
    level, title = OUTCOME.get(s.get("outcome"), ("info", s.get("outcome") or "In progress"))
    getattr(st, level)(f"**{title}**")
    reason = s.get("reason")
    for code in (reason or "").split(","):
        if code in FRIENDLY:
            what, todo = FRIENDLY[code]
            st.markdown(f"**Why:** {what}  \n**What you can do:** {todo}")
    conf = s.get("confidence")
    if conf:
        c1, c2 = st.columns([1, 3])
        c1.metric("Confidence", f"{conf['level'].upper()} ({int(conf['score'] * 100)}%)")
        c2.progress(conf["score"])
        c2.caption("Based on: " + "; ".join(conf["reasons"]) + ". Confidence comes from observable checks, not the model's opinion of itself.")
    plan = s.get("plan")
    if plan:
        st.markdown(f"**Plan** total {egp(plan['total_minor'])}")
        st.table([{"source": a["source"], "id": a["source_id"], "qty": a["quantity"], "unit price": egp(a["unit_price_minor"]),
                   "delivery": a["delivery_date"]} for a in plan["allocations"]])
    comp = s.get("compliance") or {}
    dec = comp.get("decision")
    if dec:
        st.markdown(f"**Compliance decision:** `{dec['decision']}`  ·  required approvals: "
                    f"{', '.join(dec['required_approval_roles']) or 'none'}")
        for r in dec["reasons"]:
            st.markdown(f"- {r}")
        if dec["policy_ids"]:
            st.caption("Policies cited: " + ", ".join(dec["policy_ids"]))
    with st.expander("What the agents did (audit trail)"):
        for e in s.get("events", []):
            st.write(e)


def requester_view(me):
    st.subheader("New purchase request")
    with st.form("req"):
        prods = products(me["organization_id"])
        p = st.selectbox("Product", prods, format_func=lambda r: f"{r['name']} ({r['id']})")
        c1, c2, c3 = st.columns(3)
        qty = c1.number_input("Quantity", 1, 500, 5)
        deadline = c2.date_input("Needed by", AS_OF + timedelta(days=5), min_value=AS_OF)
        budget = c3.number_input("Max budget (EGP)", 0, 100_000_000, 150_000, step=10_000)
        notes = st.text_area("Notes for the agents (optional)", "")
        autonomy = st.radio("How much should the agents do on their own?", list(AUTONOMY), index=1, format_func=lambda k: AUTONOMY[k])
        go = st.form_submit_button("Run agents")
    if go:
        rid = "req-ui-" + uuid.uuid4().hex[:8]
        req = PurchaseRequest(request_id=rid, organization_id=me["organization_id"], user_id=me["id"], product_id=p["id"],
                              quantity=int(qty), deadline=deadline, max_budget_minor=int(budget) * 100, notes=notes)
        with connect() as c:
            c.execute("INSERT INTO purchase_requests(organization_id,id,user_id,product_id,quantity,deadline,max_budget_minor,currency,notes) "
                      "VALUES (%s,%s,%s,%s,%s,%s,%s,'EGP',%s)", (req.organization_id, rid, req.user_id, req.product_id, req.quantity,
                                                                req.deadline, req.max_budget_minor, notes))
        with st.spinner("Procurement and compliance agents are working (local models can take up to a minute)..."):
            try:
                s = start(engine(st.session_state.model), req, conversation=[{"role": "user", "content": notes or f"Please buy {qty} {p['name']}."}],
                          as_of=AS_OF, autonomy=autonomy)
            except Exception as exc:  # graceful failure: never a stack trace for the user
                st.error("Something went wrong while running the agents. Nothing was ordered. Please try again.")
                st.caption(f"Technical detail for support: {type(exc).__name__}")
                return
        st.session_state.last = rid
        show_result(s, rid)

    st.subheader("My requests")
    with connect() as c:
        mine = c.execute("SELECT id, product_id, quantity, created_at FROM purchase_requests WHERE organization_id=%s AND user_id=%s "
                         "AND id LIKE 'req-ui-%%' ORDER BY created_at DESC LIMIT 10", (me["organization_id"], me["id"])).fetchall()
    g = engine(st.session_state.model)
    for r in mine:
        s = snapshot(g, r["id"])
        sub = snapshot(g, r["id"] + "-submit") if s.get("outcome") == "awaiting_submission" else {}
        cur = sub if sub.get("outcome") else s
        with st.expander(f"{r['id']} · {r['quantity']} × {r['product_id']} · {OUTCOME.get(cur.get('outcome'), ('', cur.get('outcome')))[1]}"):
            show_result(cur, r["id"])
            tid = r["id"] + "-submit" if sub.get("outcome") else r["id"]
            o = cur.get("outcome")
            b1, b2, b3 = st.columns(3)
            if o == "awaiting_submission" and b1.button("Submit for approval", key="sub" + r["id"]):
                req = PurchaseRequest.model_validate(s["request"])
                start(g, req, conversation=s.get("conversation", []), as_of=AS_OF, autonomy="assisted", thread_id=r["id"] + "-submit")
                st.rerun()
            if o == "awaiting_approvals" and b1.button("Check approvals", key="chk" + r["id"]):
                resume(g, tid, "check"); st.rerun()
            if o == "awaiting_place_order":
                if b1.button("Place order", key="ord" + r["id"], type="primary"):
                    resume(g, tid, "place_order"); st.rerun()
                if b2.button("Cancel", key="can" + r["id"]):
                    resume(g, tid, "cancel"); st.rerun()


def history_view(me):
    """C6: the user's own memory, its expiry, and erasure on request."""
    from app.memory.store import TTL_DAYS, forget_user, recall
    st.subheader("My history (what the agents remember about my requests)")
    st.caption(f"Only verified outcomes are stored (no free text). Entries expire after {TTL_DAYS['decision_outcome']} days. "
               "Only you can see them.")
    rows = recall(me["organization_id"], me["id"], 20, dsn())
    if not rows:
        st.info("No history yet.")
    else:
        st.dataframe([{"request": r["source_request_id"], "kind": r["kind"], **r["content"], "expires": r["expires_at"][:10]}
                      for r in rows], width="stretch")
        if st.button("Forget my history", key="forget"):
            n = forget_user(me["organization_id"], me["id"], dsn())
            st.success(f"Deleted {n} entries.")
            st.rerun()


def approver_view(me):
    st.subheader(f"Approval inbox: {me['role']}")
    ctx = AuthContext(organization_id=me["organization_id"], user_id=me["id"])
    with tenant_tx(me["organization_id"]) as c:
        rows = c.execute("SELECT * FROM approvals WHERE status='pending' AND required_role=%s ORDER BY created_at DESC LIMIT 20",
                         (me["role"],)).fetchall()
    if not rows:
        st.info("Nothing is waiting for you.")
    for a in rows:
        ctxj = a["context"] or {}
        kind = "ESCALATION" if a["kind"] == "escalation" else "Approval"
        with st.expander(f"{kind} · {a['request_id']} · {egp(a['total_minor'])} · requested by {a['requested_by']}", expanded=True):
            st.markdown(f"**Product:** {ctxj.get('product_id')} × {ctxj.get('quantity')}  ·  **Plan total:** {egp(a['total_minor'])}"
                        + (f"  ·  **Budget left:** {egp(ctxj['budget_available_minor'])}" if ctxj.get("budget_available_minor") is not None else ""))
            for v in ctxj.get("violations", []):
                st.warning(f"{v['code']}: {v['message']} ({v.get('policy_id') or 'integrity check'})")
            if ctxj.get("policy_ids"):
                st.caption("Policies: " + ", ".join(ctxj["policy_ids"]))
            st.caption(f"Agent's note: {ctxj.get('agent_reason', '')}  ·  expires {a['expires_at']:%Y-%m-%d %H:%M}")
            why = st.text_input("Reason for your decision", key="why" + a["id"])
            c1, c2 = st.columns(2)
            for col, verdict in ((c1, "approved"), (c2, "rejected")):
                if col.button(verdict.capitalize(), key=verdict + a["id"], disabled=not why.strip()):
                    r = decide(ctx, a["id"], verdict, why)
                    (st.success if r.ok else st.error)(f"{verdict.capitalize()}." if r.ok else r.error.message)
                    if r.ok:
                        st.rerun()


def audit_view(me):
    st.subheader("Audit log (append-only)")
    with tenant_tx(me["organization_id"]) as c:
        rows = c.execute("SELECT at, actor_id, action, request_id, detail FROM audit_logs WHERE action <> 'tool_call' "
                         "ORDER BY id DESC LIMIT 50").fetchall()
    st.dataframe([{**r, "detail": json.dumps(r["detail"])[:160]} for r in rows], width="stretch")


def main():
    st.set_page_config(page_title="Procurement agents", layout="wide")
    st.title("Intelligent procurement")
    st.session_state.setdefault("model", os.getenv("UI_MODEL", "live"))
    with st.sidebar:
        st.header("Demo sign-in")
        us = users()
        me = st.selectbox("Who are you?", us, format_func=lambda u: f"{u['display_name']} · {u['role']} · {ORGS[u['organization_id']]}")
        st.session_state.model = st.radio("Model", ["live", "scripted"], index=0 if st.session_state.model == "live" else 1,
                                          help="live = the configured LLM (Ollama/Groq/Gemini); scripted = deterministic demo, no LLM.")
        st.caption(f"Model: {os.getenv('LLM_PROVIDER', 'ollama')}/{os.getenv('LLM_MODEL', '-')}" if st.session_state.model == "live" else "Scripted demo model")
    tabs = st.tabs(["Request", "Approvals inbox", "My history", "Audit log"])
    with tabs[0]:
        requester_view(me)
    with tabs[1]:
        if me["role"] in ("manager", "finance_director", "security_officer"):
            approver_view(me)
        else:
            st.info("Your role does not approve purchases. Sign in as a manager, finance director or security officer.")
    with tabs[2]:
        history_view(me)
    with tabs[3]:
        audit_view(me)


main()
