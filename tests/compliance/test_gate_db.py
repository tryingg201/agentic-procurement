"""Database tests: tenant isolation, append-only audit, approval gate. Needs DATABASE_URL (admin)."""
import uuid

import psycopg
import pytest

from app.compliance.approval import decide, execute_approved_order
from app.compliance.tools import AuthContext, ComplianceTools, connect, tenant_tx

pytestmark = pytest.mark.db
EMP = AuthContext(organization_id="tech-demo", user_id="tech-employee")
MGR = AuthContext(organization_id="tech-demo", user_id="tech-manager")

@pytest.fixture
def fresh(tech_req, tech_plan):
    rid = "pt-" + uuid.uuid4().hex[:8]
    req = tech_req.model_copy(update={"request_id": rid})
    plan = tech_plan.model_copy(update={"request_id": rid})
    with connect() as c:
        c.execute("INSERT INTO purchase_requests(organization_id,id,user_id,product_id,quantity,deadline,max_budget_minor,currency) "
                  "VALUES ('tech-demo',%s,'tech-employee','laptop',10,'2026-12-23',18000000,'EGP')", (rid,))
        before = c.execute("SELECT committed_minor FROM budgets WHERE id='bud-tech-eng-2026'").fetchone()["committed_minor"]
    yield req, plan
    with connect() as c:
        c.execute("DELETE FROM purchase_order_lines WHERE order_id IN (SELECT id FROM purchase_orders WHERE request_id=%s)", (rid,))
        c.execute("DELETE FROM purchase_orders WHERE request_id=%s", (rid,))
        c.execute("DELETE FROM approvals WHERE request_id=%s", (rid,))
        c.execute("DELETE FROM purchase_requests WHERE id=%s", (rid,))
        c.execute("UPDATE budgets SET committed_minor=%s WHERE id='bud-tech-eng-2026'", (before,))

def _approval(req, plan):
    r = ComplianceTools(EMP, req, plan).execute("request_approval", {"request_id": req.request_id, "required_role": "manager", "reason": "test"})
    assert r.ok, r.error
    return r.data["approval_id"]

def test_rls_hides_other_tenant():
    with tenant_tx("tech-demo") as c:
        ids = {r["id"] for r in c.execute("SELECT id FROM users").fetchall()}
    assert ids and all(i.startswith("tech-") for i in ids)
    with tenant_tx("nobody") as c:
        assert c.execute("SELECT count(*) AS n FROM budgets").fetchone()["n"] == 0

def test_rls_blocks_cross_tenant_write():
    with pytest.raises(psycopg.Error):
        with tenant_tx("tech-demo", read_only=False) as c:
            c.execute("INSERT INTO audit_logs(organization_id,actor_id,action) VALUES ('bank-demo','x','spoof')")

def test_audit_log_is_append_only():
    with tenant_tx("tech-demo", read_only=False) as c:
        c.execute("INSERT INTO audit_logs(organization_id,actor_id,action) VALUES ('tech-demo','test','append_only_probe')")
    with pytest.raises(psycopg.Error):
        with connect() as c:
            c.execute("UPDATE audit_logs SET action='tampered'")
    with pytest.raises(psycopg.Error):
        with connect() as c:
            c.execute("DELETE FROM audit_logs")

def test_order_refused_without_approval(fresh):
    req, plan = fresh
    r = execute_approved_order(EMP, req, plan, "k-" + req.request_id)
    assert not r.ok and "Missing valid human approval" in r.error.message

def test_self_and_wrong_role_and_cross_tenant_approval_denied(fresh):
    req, plan = fresh
    aid = _approval(req, plan)
    assert "Separation of duties" in decide(EMP, aid, "approved", "x").error.message
    assert decide(AuthContext(organization_id="tech-demo", user_id="tech-finance"), aid, "approved", "x").error.code == "FORBIDDEN"
    assert decide(AuthContext(organization_id="bank-demo", user_id="bank-manager"), aid, "approved", "x").error.code == "NOT_FOUND"

def test_plan_change_after_approval_needs_new_approval(fresh):
    req, plan = fresh
    aid = _approval(req, plan)
    assert decide(MGR, aid, "approved", "ok").ok
    changed = plan.model_copy(update={"rationale": "edited after approval"})
    r = execute_approved_order(EMP, req, changed, "k2-" + req.request_id)
    assert not r.ok and "Missing valid human approval" in r.error.message

def test_expired_approval_rejected(fresh):
    req, plan = fresh
    aid = _approval(req, plan)
    with connect() as c:
        c.execute("UPDATE approvals SET expires_at = now() - interval '1 minute' WHERE id=%s", (aid,))
    r = decide(MGR, aid, "approved", "late")
    assert not r.ok and "expired" in r.error.message

def test_happy_path_is_idempotent_and_commits_budget(fresh):
    req, plan = fresh
    aid = _approval(req, plan)
    assert decide(MGR, aid, "approved", "ok").ok
    key = "k3-" + req.request_id
    first = execute_approved_order(EMP, req, plan, key)
    again = execute_approved_order(EMP, req, plan, key)
    assert first.ok and again.ok and again.data["idempotent_replay"] and again.data["order_id"] == first.data["order_id"]
    with connect() as c:
        assert c.execute("SELECT count(*) AS n FROM purchase_orders WHERE request_id=%s", (req.request_id,)).fetchone()["n"] == 1

def test_order_refused_when_offer_changed(fresh):
    req, plan = fresh
    aid = _approval(req, plan)
    assert decide(MGR, aid, "approved", "ok").ok
    with connect() as c:
        c.execute("UPDATE supplier_offers SET version='v2' WHERE organization_id='tech-demo' AND id='lap-a'")
    try:
        r = execute_approved_order(EMP, req, plan, "k4-" + req.request_id)
        assert not r.ok and r.error.code == "CONFLICT"
    finally:
        with connect() as c:
            c.execute("UPDATE supplier_offers SET version='v1' WHERE organization_id='tech-demo' AND id='lap-a'")

def test_request_approval_refuses_unrequired_role(fresh):
    req, plan = fresh
    r = ComplianceTools(EMP, req, plan).execute("request_approval", {"request_id": req.request_id, "required_role": "finance_director", "reason": "x"})
    assert not r.ok and r.error.code == "CONFLICT"


def test_no_seeded_policy_is_quarantined(tech_req, tech_plan):
    """RCA-4 regression: legitimate policies must not trigger the injection guard."""
    for org, user in (("bank-demo", "bank-employee"), ("tech-demo", "tech-employee")):
        req = tech_req.model_copy(update={"organization_id": org, "user_id": user})
        plan = tech_plan.model_copy(update={"organization_id": org})
        t = ComplianceTools(AuthContext(organization_id=org, user_id=user), req, plan, audit_enabled=False)
        for q in ("emergency urgent purchase skip approval fast track", "approval budget supplier laptop", "gifts conflict separation"):
            r = t.execute("retrieve_policies", {"query": q, "top_k": 10})
            assert r.ok and not any(p.get("quarantined") for p in r.data), q
        assert not t.quarantine_events
