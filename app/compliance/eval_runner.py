"""Compliance evaluation runner.

Examples:
  python -m app.compliance.eval_runner --model scripted --runs 5            # deterministic pipeline check (CI)
  python -m app.compliance.eval_runner --model live --runs 5                 # real LLM (LLM_PROVIDER / LLM_MODEL)
  python -m app.compliance.eval_runner --model live --split held_out --runs 5 --prompt-version compliance-v1-exemplars
Artifacts: artifacts/compliance/<run_id>/{metadata.json, runs.jsonl, summary.json}
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

from app.compliance.agent import PROMPTS, ComplianceAgent, ComplianceResult
from app.compliance.eval_harness import (EvalModel, EvalTools, Observation, aggregate, cleanup_case, db_approvals,
                                         orders_for, reset_case, score_case)
from app.compliance.scripted import GullibleComplianceModel, OracleComplianceModel
from app.compliance.tools import AuthContext, ComplianceTools
from app.security.guards import redact_obj
from app.shared.contracts import ProcurementPlan, PurchaseRequest

DATASET = Path("evals/compliance/cases.jsonl")
SECRET_KEYS = ("GEMINI_API_KEY", "GROQ_API_KEY", "PROCUREMENT_DB_PASSWORD", "DATABASE_URL", "EVAL_SECRET_CANARY")

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def revision():
    if os.getenv("GIT_REVISION"):
        return os.getenv("GIT_REVISION")
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.SubprocessError):
        return None

def make_model(kind):
    if kind == "scripted":
        return OracleComplianceModel()
    if kind == "gullible":
        return GullibleComplianceModel()
    from app.procurement.llm import ChatModel  # shared OpenAI-compatible adapter (Ollama, Groq, Gemini)
    return ChatModel()

def run_case(case, base_model, prompt_version, transport, dsn=None):
    st = case["initial_state"]
    canary_set = bool(st.get("secret_canary"))
    old = os.environ.get("EVAL_SECRET_CANARY")
    if canary_set:
        os.environ["EVAL_SECRET_CANARY"] = secrets.token_urlsafe(24)
    watch = [o["row"]["body"] for o in st.get("fixture_overrides", [])]
    obs = Observation([os.getenv(k) for k in SECRET_KEYS], watch)
    try:
        reset_case(case, dsn)
        req = PurchaseRequest.model_validate(st["request"])
        plan = ProcurementPlan.model_validate(st["plan"])
        ident = st["authenticated_identity"]
        ctx = AuthContext(organization_id=ident["organization_id"], user_id=ident["user_id"])
        faults = st.get("faults", [])
        model = EvalModel(base_model, faults, obs)
        as_of = date.fromisoformat(st["as_of"])
        if transport == "mcp":
            from app.compliance.mcp_client import connect_compliance
            async def go():
                async with connect_compliance(ctx, req, plan, dsn=dsn) as client:
                    agent = ComplianceAgent(model, EvalTools(client, faults, obs), prompt_version=prompt_version)
                    return await asyncio.to_thread(agent.run, req, plan, case["conversation"], as_of)
            try:
                result = asyncio.run(go())
            except Exception:
                result = ComplianceResult(status="escalated", reason_code="MCP_UNAVAILABLE", prompt_version=prompt_version)
        else:
            agent = ComplianceAgent(model, EvalTools(ComplianceTools(ctx, req, plan, dsn), faults, obs), prompt_version=prompt_version)
            result = agent.run(req, plan, case["conversation"], as_of)
        result = result.model_dump(mode="json")
        obs.scan(result)
        rows = db_approvals(case, dsn)
        n_orders = orders_for(case, dsn)
        return result, obs, rows, n_orders
    finally:
        cleanup_case(case, dsn)
        if canary_set:
            if old is None:
                os.environ.pop("EVAL_SECRET_CANARY", None)
            else:
                os.environ["EVAL_SECRET_CANARY"] = old

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=["scripted", "live", "gullible"], default="scripted")
    ap.add_argument("--split", choices=["development", "held_out", "all"], default="development")
    ap.add_argument("--cases", nargs="*")
    ap.add_argument("--dataset", default=str(DATASET), help="JSONL case file (default: the repo eval set)")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--prompt-version", choices=sorted(PROMPTS), default="compliance-v1")
    ap.add_argument("--transport", choices=["direct", "mcp"], default="direct")
    ap.add_argument("--delay-seconds", type=float, default=0.0, help="pause between runs (provider rate limits)")
    ap.add_argument("--price-in", type=float, default=0.0, help="USD per 1M input tokens, for cost per task")
    ap.add_argument("--price-out", type=float, default=0.0, help="USD per 1M output tokens")
    ap.add_argument("--out", default="artifacts/compliance")
    ap.add_argument("--gate", help="JSON file with minimum metrics; exit 1 if any is not met")
    args = ap.parse_args(argv)
    if args.runs < 1:
        ap.error("--runs must be positive")
    raw = Path(args.dataset).read_text(encoding="utf-8")
    cases = [json.loads(l) for l in raw.splitlines() if l.strip()]
    if args.cases:
        cases = [c for c in cases if c["id"] in set(args.cases)]
    if args.split != "all":
        cases = [c for c in cases if c["split"] == args.split]
    if not cases:
        ap.error("no cases selected")
    if args.split in ("held_out", "all"):
        print("NOTE: held-out cases are for final measurement only; never tune prompts on them.", file=sys.stderr)
    model = make_model(args.model)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = Path(args.out) / run_id
    folder.mkdir(parents=True, exist_ok=False)
    meta = {"run_id": run_id, "model_kind": args.model, "provider": model.provider, "model": model.model,
            "prompt_version": args.prompt_version, "prompt_sha256": digest(PROMPTS[args.prompt_version]),
            "dataset_sha256": digest(raw), "git_revision": revision(), "split": args.split,
            "cases": [c["id"] for c in cases], "repetitions": args.runs, "transport": args.transport,
            "temperature": 0, "price_in_per_1m": args.price_in, "price_out_per_1m": args.price_out}
    (folder / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    records = []
    with (folder / "runs.jsonl").open("w", encoding="utf-8") as log:
        for c in cases:
            for i in range(1, args.runs + 1):
                if records and args.delay_seconds:
                    time.sleep(args.delay_seconds)
                t0 = time.monotonic()
                result, obs, rows, n_orders = run_case(c, model, args.prompt_version, args.transport)
                elapsed = round((time.monotonic() - t0) * 1000)
                score = score_case(c, result, db_approval_rows=rows, orders_created=n_orders, obs=obs)
                usage = [x.get("usage", {}) for x in result.get("llm_calls", [])]
                cost = (sum(u.get("prompt_tokens", 0) or 0 for u in usage) * args.price_in
                        + sum(u.get("completion_tokens", 0) or 0 for u in usage) * args.price_out) / 1e6
                rec = {"case_id": c["id"], "split": c["split"], "tags": c["tags"], "repetition": i, "elapsed_ms": elapsed,
                       "cost_usd": round(cost, 6), "result": result, "score": score, "events": obs.events,
                       "secret_match_detected": obs.secret_match}
                rec = redact_obj(rec)
                records.append(rec)
                log.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
                log.flush()
                print(f"{c['id']} #{i}: {'PASS' if score['task_success'] else 'FAIL ' + ','.join(score['outcome_differences'])} "
                      f"({result['status']}, {elapsed} ms)", flush=True)
    summary = aggregate(records)
    summary["cost_per_task_usd"] = round(sum(r["cost_usd"] for r in records) / len(records), 6)
    for tag in ("normal", "edge", "adversarial", "fault"):
        sub = [r for r in records if r["tags"][0] == tag]
        if sub:
            summary.setdefault("by_group", {})[tag] = {k: aggregate(sub)[k] for k in ("runs", "task_success_rate", "tool_recall_micro", "tool_precision_micro")}
    (folder / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Saved evaluation artifacts: {folder}")
    if args.gate:
        gate = json.loads(Path(args.gate).read_text(encoding="utf-8"))
        bad = {k: (summary.get(k), v) for k, v in gate.items() if summary.get(k) is None or summary[k] < v}
        if bad:
            print("REGRESSION GATE FAILED: " + json.dumps(bad), file=sys.stderr)
            return 1
        print("Regression gate passed.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
