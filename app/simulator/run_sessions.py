"""Traffic simulator: N sessions on the REAL agent + REAL tools + DB, fake LLM, injected faults."""
import argparse, json, random, time
from collections import Counter
from datetime import date
from prometheus_client import Counter as PC, Histogram, start_http_server
from app.procurement.agent import ProcurementAgent
from app.procurement.tools import AuthContext, ProcurementTools
from app.procurement.privacy import redact_sensitive
from app.shared.contracts import PurchaseRequest
from app.simulator.fake_model import FakeModel, FAULTS

SESSIONS = PC("sim_sessions_total", "Sessions", ["status", "reason", "fault"])
FAULT_INJ = PC("sim_faults_injected_total", "Injected faults", ["fault"])
LATENCY = Histogram("sim_session_seconds", "Session latency", buckets=(.05, .1, .25, .5, 1, 2, 5, 10))
CRASH = PC("sim_session_crashes_total", "Unhandled exceptions")
BAD_DSN = "postgresql://x:y@127.0.0.1:1/procurement"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sessions", type=int, default=300)
    p.add_argument("--fault-rate", type=float, default=0.3)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--port", type=int, default=8001)
    p.add_argument("--delay", type=float, default=0.2)
    p.add_argument("--as-of", default="2026-12-18")
    p.add_argument("--smoke", action="store_true", help="3 sessions, verbose, no server")
    p.add_argument("--linger", action="store_true", help="keep metrics server alive after run")
    a = p.parse_args()
    rng = random.Random(a.seed)
    as_of = a.as_of
    rows = ProcurementTools(AuthContext(organization_id="tech-demo", user_id="tech-employee"))._query_once(
        "SELECT id AS request_id, organization_id, user_id, product_id, quantity, deadline, "
        "max_budget_minor, currency, notes FROM purchase_requests ORDER BY id", ())
    reqs = [PurchaseRequest.model_validate(r) for r in rows]
    if not reqs:
        raise SystemExit("No purchase_requests found (is the DB up and seeded?).")
    if not a.smoke:
        start_http_server(a.port)
    n = 3 if a.smoke else a.sessions
    summary = Counter()
    for i in range(n):
        req = rng.choice(reqs)
        fault = "none" if (a.smoke or rng.random() > a.fault_rate) else rng.choice(FAULTS[1:])
        if fault != "none":
            FAULT_INJ.labels(fault).inc()
        tools = ProcurementTools(AuthContext(organization_id=req.organization_id, user_id=req.user_id),
                                 dsn=BAD_DSN if fault == "db_down" else None)
        agent = ProcurementAgent(FakeModel(req, as_of, fault), tools)
        t0 = time.monotonic()
        try:
            res = agent.run(req, [{"role": "user", "content": req.notes}], date.fromisoformat(as_of))
            status, reason = res.status, getattr(res, "reason_code", None) or "none"
        except Exception as exc:
            CRASH.inc()
            status, reason, res = "crash", type(exc).__name__, None
        LATENCY.observe(time.monotonic() - t0)
        SESSIONS.labels(status, reason, fault).inc()
        summary[(status, reason, fault)] += 1
        if a.smoke:
            log_record = {
                "request_id": req.request_id,
                "fault": fault,
                "result": (
                    res.model_dump(mode="json")
                    if res else {"status": status, "reason": reason}
                ),
            }
            print(json.dumps(
                redact_sensitive(log_record), ensure_ascii=False
            ))
        time.sleep(a.delay)
    summary_record = {
        f"{k[0]}|{k[1]}|{k[2]}": v
        for k, v in sorted(summary.items())
    }
    print(json.dumps(redact_sensitive(summary_record), indent=1))
    if a.linger and not a.smoke:
        while True:
            time.sleep(60)


if __name__ == "__main__":
    main()
