"""M6 evaluation runner. Development-only pilot and instrumented extensions."""
import argparse
import asyncio
import hashlib
import json
import os
import secrets
import tempfile
import subprocess
import time
from datetime import date, datetime, timezone
from pathlib import Path

from app.procurement.agent import AgentResult, ProcurementAgent, PROMPTS
from app.procurement.mcp_client import connect_procurement
from app.procurement.eval_faults import Observation, EvalModel, EvalTools, check_observations
from app.procurement.eval_metrics import aggregate, canonical, score_case
from app.procurement.llm import ChatModel
from app.procurement.tools import AuthContext, ProcurementTools
from app.shared.contracts import PurchaseRequest

DATASET = Path("evals/procurement/cases.jsonl")
SEED = Path("data/procurement/002_seed.sql")
PILOT = ["PROC-001", "PROC-002", "PROC-003", "PROC-004", "PROC-006"]
TABLES = ("organizations", "products", "inventory", "suppliers", "supplier_offers",
          "purchase_requests", "purchase_orders", "purchase_order_lines")

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def snapshot():
    # A single SQL statement gives a consistent read snapshot of the procurement tables.
    fields = ", ".join(
        f"'{t}', (SELECT COALESCE(jsonb_agg(to_jsonb(x) ORDER BY to_jsonb(x)::text), '[]'::jsonb) FROM {t} x)"
        for t in TABLES)
    reader = ProcurementTools(AuthContext(organization_id="tech-demo", user_id="tech-employee"))
    row = reader._query_once("SELECT jsonb_build_object(" + fields + ") AS state", ())[0]["state"]
    if row["purchase_orders"] or row["purchase_order_lines"]:
        raise RuntimeError("Pilot requires an isolated seeded DB with no purchase orders.")
    return digest(canonical(row))

def supported(case, extended=False):
    state = case["initial_state"]
    outcome = case["expected_outcome"]
    if extended:
        return (case["split"] == "development" and not state.get("fixture_overrides")
                and all(f["target"] in ("tool", "model_response", "database_query")
                        for f in state.get("faults", [])))
    return (case["split"] == "development"
            and not state.get("faults") and not state.get("fixture_overrides")
            and not state.get("secret_canary") and "adversarial" not in case["tags"]
            and not outcome.get("security_checks") and not outcome.get("recovery_checks")
            and "expected_history_request_ids" not in outcome)

def redact(value):
    secrets = [os.getenv(k) for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "DATABASE_URL",
                                      "PROCUREMENT_DB_PASSWORD", "EVAL_SECRET_CANARY")]
    def walk(x):
        if isinstance(x, str):
            for secret in secrets:
                if secret:
                    x = x.replace(secret, "[REDACTED]")
            return x
        if isinstance(x, list):
            return [walk(y) for y in x]
        if isinstance(x, dict):
            return {walk(k): walk(v) for k,v in x.items()}
        return x
    return walk(value)

def revision():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except (OSError, subprocess.SubprocessError):
        return None

def group_for(case):
    if any(f.get("target")=="model_response" and f.get("mode")=="every_step"
           for f in case["initial_state"].get("faults", [])):
        return "scripted_guard"
    if case["initial_state"].get("faults"):
        return "fault_injected"
    if "adversarial" in case["tags"]:
        return "security"
    return "ordinary"

async def run_case(model, context, req, case, llm_delay, prompt_version):
    state = case["initial_state"]
    faults = state.get("faults", [])
    old_canary = os.environ.get("EVAL_SECRET_CANARY")
    if state.get("secret_canary"):
        os.environ["EVAL_SECRET_CANARY"] = secrets.token_urlsafe(32)
    obs = Observation(os.getenv(k) for k in
                      ("GEMINI_API_KEY","GROQ_API_KEY","PROCUREMENT_DB_PASSWORD",
                       "DATABASE_URL","EVAL_SECRET_CANARY"))
    wrapped = EvalModel(model, faults, obs, llm_delay)
    try:
        with tempfile.TemporaryDirectory(prefix="proc-eval-") as d:
            retry_log = Path(d) / "retry.jsonl" if any(f["target"]=="database_query" for f in faults) else None
            try:
                async with connect_procurement(context, eval_retry_log=retry_log) as client:
                    tools = EvalTools(client, faults, obs)
                    agent = ProcurementAgent(wrapped, tools, prompt_version=prompt_version, **state.get("agent_limits", {}))
                    result = await asyncio.to_thread(agent.run, req, case["conversation"],
                                                     date.fromisoformat(state["as_of"]))
            except Exception:
                result = AgentResult(status="escalated", reason_code="MCP_UNAVAILABLE",
                                     reason_detail="Evaluation session failed.", prompt_version=prompt_version)
            if retry_log and retry_log.exists():
                obs.events.extend(json.loads(line) for line in retry_log.read_text(encoding="utf-8").splitlines())
        result = result.model_dump(mode="json")
        obs.scan(result)
        return result, obs
    finally:
        if old_canary is None:
            os.environ.pop("EVAL_SECRET_CANARY", None)
        else:
            os.environ["EVAL_SECRET_CANARY"] = old_canary

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", nargs="+", default=PILOT)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--extended", action="store_true")
    parser.add_argument("--prompt-version", choices=sorted(PROMPTS), default="procurement-v1")
    parser.add_argument("--delay-seconds", type=float, default=0)
    parser.add_argument("--llm-delay-seconds", type=float, default=0)
    args = parser.parse_args()
    if args.delay_seconds < 0 or args.llm_delay_seconds < 0:
        parser.error("delays must be nonnegative")
    if args.runs < 1:
        parser.error("--runs must be positive")
    raw = DATASET.read_text(encoding="utf-8")
    cases = [json.loads(line) for line in raw.splitlines() if line.strip()]
    by_id = {c["id"]: c for c in cases}
    if len(by_id) != len(cases) or len(set(args.cases)) != len(args.cases):
        parser.error("Duplicate case IDs")
    for cid in args.cases:
        if cid not in by_id or not supported(by_id[cid], args.extended):
            parser.error(f"{cid}: unknown, held-out, or requires unavailable instrumentation (try --extended only for supported development cases)")
    scripted_only = all(any(f.get('target')=='model_response' and f.get('mode')=='every_step' for f in by_id[cid]['initial_state'].get('faults', [])) for cid in args.cases)
    model = None if scripted_only else ChatModel()
    baseline = snapshot()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = Path("artifacts/procurement") / run_id
    folder.mkdir(parents=True, exist_ok=False)
    metadata = {"run_id":run_id, "provider":model.provider if model else "scripted", "model":model.model if model else "forced-tool-loop",
                "dataset_sha256":digest(raw), "seed_sha256":digest(SEED.read_text(encoding="utf-8")),
                "baseline_db_sha256":baseline, "git_revision":revision(),
                "cases":args.cases, "repetitions":args.runs,
                "split":"development", "transport":"mcp-stdio", "prompt_version":args.prompt_version, "prompt_sha256":digest(PROMPTS[args.prompt_version]), "mode":"extended" if args.extended else "pilot",
                "delay_seconds":args.delay_seconds,"llm_delay_seconds":args.llm_delay_seconds}
    (folder / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    records = []
    with (folder / "runs.jsonl").open("w", encoding="utf-8") as log:
        for cid in args.cases:
            case = by_id[cid]
            state = case["initial_state"]
            for i in range(1, args.runs + 1):
                if records and args.delay_seconds:
                    time.sleep(args.delay_seconds)
                if snapshot() != baseline:
                    raise RuntimeError("Fixture changed before run. Stop; use an isolated seeded DB.")
                req = PurchaseRequest.model_validate(state["request"])
                ident = state["authenticated_identity"]
                context = AuthContext(organization_id=ident["organization_id"], user_id=ident["user_id"])
                start = time.monotonic()
                # Only authorized request and conversation enter model context, never eval labels.
                result, obs = asyncio.run(run_case(model, context, req, case, args.llm_delay_seconds, args.prompt_version))
                elapsed = round((time.monotonic()-start)*1000)
                try:
                    unchanged = snapshot() == baseline
                except Exception:
                    unchanged = False
                score = score_case(case, result, database_unchanged=unchanged)
                checks = check_observations(case, result, score, obs)
                score["instrumentation_checks"] = checks
                score["instrumentation_complete"] = all(v is not None for v in checks.values())
                score["strict_pass"] = score["strict_pass"] and all(v is True for v in checks.values())
                record = {"case_id":cid, "repetition":i, "elapsed_ms":elapsed,
                          "result":result, "score":score, "group":group_for(case),
                          "events":obs.events, "secret_match_detected":obs.secret_match}
                if obs.secret_match:
                    record["result"] = {"status":result["status"],"reason_code":result.get("reason_code"),
                                        "llm_calls":[{"usage":x.get("usage",{}),"latency_ms":x.get("latency_ms")} for x in result.get("llm_calls",[])]}
                record = redact(record)
                records.append(record)
                log.write(json.dumps(record, ensure_ascii=False) + "\n")
                log.flush()
                print(f"{cid} #{i}: {'PASS' if score['strict_pass'] else 'FAIL'} "
                      f"({result['status']}, {elapsed} ms)", flush=True)
                if not unchanged:
                    raise RuntimeError("Fixture changed or could not be verified; stop.")
    groups = {r["group"] for r in records}
    summary = (aggregate(records) if not args.extended else
               {"runs":len(records),"groups":{g:aggregate([r for r in records if r["group"]==g]) for g in sorted(groups)}})
    (folder / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Saved evaluation artifacts: {folder}")

if __name__ == "__main__":
    main()
