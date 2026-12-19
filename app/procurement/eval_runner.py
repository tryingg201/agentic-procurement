"""M6 pilot runner. Live MCP + model, development cases only."""
import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import time
from datetime import date, datetime, timezone
from pathlib import Path

from app.procurement.agent import AgentResult
from app.procurement.demo import run_mcp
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

def supported(case):
    state = case["initial_state"]
    outcome = case["expected_outcome"]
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

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", nargs="+", default=PILOT)
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    raw = DATASET.read_text(encoding="utf-8")
    cases = [json.loads(line) for line in raw.splitlines() if line.strip()]
    by_id = {c["id"]: c for c in cases}
    if len(by_id) != len(cases) or len(set(args.cases)) != len(args.cases):
        parser.error("Duplicate case IDs")
    for cid in args.cases:
        if cid not in by_id or not supported(by_id[cid]):
            parser.error(f"{cid}: unknown, held-out, or requires instrumentation not available in pilot")
    model = ChatModel()
    baseline = snapshot()
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = Path("artifacts/procurement") / run_id
    folder.mkdir(parents=True, exist_ok=False)
    metadata = {"run_id":run_id, "provider":model.provider, "model":model.model,
                "dataset_sha256":digest(raw), "seed_sha256":digest(SEED.read_text(encoding="utf-8")),
                "baseline_db_sha256":baseline, "git_revision":revision(),
                "cases":args.cases, "repetitions":args.runs,
                "split":"development", "transport":"mcp-stdio", "mode":"pilot"}
    (folder / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    records = []
    with (folder / "runs.jsonl").open("w", encoding="utf-8") as log:
        for cid in args.cases:
            case = by_id[cid]
            state = case["initial_state"]
            for i in range(1, args.runs + 1):
                if snapshot() != baseline:
                    raise RuntimeError("Fixture changed before run. Stop; use an isolated seeded DB.")
                req = PurchaseRequest.model_validate(state["request"])
                ident = state["authenticated_identity"]
                context = AuthContext(organization_id=ident["organization_id"], user_id=ident["user_id"])
                start = time.monotonic()
                # Only authorized request and conversation enter model context, never eval labels.
                result = asyncio.run(run_mcp(model, context, req, case["conversation"],
                                             date.fromisoformat(state["as_of"]))).model_dump(mode="json")
                elapsed = round((time.monotonic()-start)*1000)
                try:
                    unchanged = snapshot() == baseline
                except Exception:
                    unchanged = False
                score = score_case(case, result, database_unchanged=unchanged)
                record = {"case_id":cid, "repetition":i, "elapsed_ms":elapsed,
                          "result":result, "score":score}
                record = redact(record)
                records.append(record)
                log.write(json.dumps(record, ensure_ascii=False) + "\n")
                log.flush()
                print(f"{cid} #{i}: {'PASS' if score['strict_pass'] else 'FAIL'} "
                      f"({result['status']}, {elapsed} ms)", flush=True)
                if not unchanged:
                    raise RuntimeError("Fixture changed or could not be verified; stop.")
    summary = aggregate(records)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Saved pilot artifacts: {folder}")

if __name__ == "__main__":
    main()
