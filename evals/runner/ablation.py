"""C8 ablation: single agent (all tools) vs two agents + LangGraph orchestrator, same cases.

python evals/runner/ablation.py --model scripted --runs 1            # pipeline check (CI)
python evals/runner/ablation.py --model live --runs 5                # real LLM (LLM_PROVIDER / LLM_MODEL)
Writes artifacts/ablation/<run_id>.json and prints a comparison table.
"""
import argparse
import json
import os
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from langgraph.checkpoint.memory import MemorySaver  # noqa: E402

from app.compliance.tools import connect  # noqa: E402
from app.orchestrator.graph import build_graph, start  # noqa: E402
from app.orchestrator.single_agent import SingleAgent, SingleAgentTools  # noqa: E402
from app.shared.contracts import PurchaseRequest  # noqa: E402

CASES = Path("evals/e2e/cases.jsonl")


class Counting:
    def __init__(self, d, tally):
        self.d, self.t = d, tally
        self.provider, self.model = d.provider, d.model

    def chat(self, messages, tools):
        t0 = time.monotonic()
        msg, tel = self.d.chat(messages, tools)
        u = (tel or {}).get("usage") or {}
        self.t["llm_calls"] += 1
        self.t["tokens"] += u.get("total_tokens") or 0
        self.t["llm_ms"] += (time.monotonic() - t0) * 1000
        return msg, tel


def models(kind):
    if kind == "scripted":
        from app.compliance.scripted import OracleComplianceModel
        from app.orchestrator.scripted_single import ScriptedSingleModel
        from simulator.scripted_procurement import ScriptedProcurementModel
        return (lambda a: ScriptedProcurementModel() if a == "procurement" else OracleComplianceModel()), ScriptedSingleModel
    from app.procurement.ablation_llm import AblationChatModel
    return (lambda a: AblationChatModel()), AblationChatModel


def reset(req_id):
    with connect() as c:
        c.execute("DELETE FROM approvals WHERE request_id=%s", (req_id,))


def run_multi(case, factory, tally):
    req = PurchaseRequest.model_validate(case["request"])
    g = build_graph(lambda a: Counting(factory(a), tally), checkpointer=MemorySaver(), memory=False)  # comparable with single agent
    s = start(g, req, conversation=case["conversation"], as_of=date.fromisoformat(case["as_of"]), autonomy="assisted")
    comp = s.get("compliance") or {}
    roles = sorted((comp.get("decision") or {}).get("required_approval_roles", []))
    tools = len((comp.get("tool_calls") or [])) + sum(1 for e in s.get("events", []) if e["node"] == "procurement" and e.get("tool_calls")) * 0
    tools += sum(e.get("tool_calls", 0) for e in s.get("events", []) if e["node"] == "procurement")
    o = s.get("outcome")
    norm = {"awaiting_approvals": "approve", "escalated": "escalate", "revise_exhausted": "revise_exhausted",
            "blocked": "blocked", "no_feasible_plan": "no_feasible_plan"}.get(o, "failed")
    return norm, roles, tools, s.get("replans", 0), s.get("reason")


def run_single(case, single_cls, tally):
    req = PurchaseRequest.model_validate(case["request"])
    tools = SingleAgentTools(req, date.fromisoformat(case["as_of"]))
    r = SingleAgent(Counting(single_cls(), tally), tools).run(case["conversation"])
    why = r.get("reason") or ""
    if r.get("error"):
        why += f" ({r['error']})"
    return r["outcome"], sorted(r.get("roles", [])), len(r["tool_calls"]), max(0, r.get("proposals", 1) - 1), why


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=["scripted", "live"], default="scripted")
    ap.add_argument("--modes", nargs="+", default=["single", "multi"])
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--cases", nargs="*")
    ap.add_argument("--delay-seconds", type=float, default=0)
    ap.add_argument("--min-success", type=float, help="exit 1 if any mode is below this success rate (CI)")
    a = ap.parse_args()
    cases = [json.loads(l) for l in CASES.read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.cases:
        cases = [c for c in cases if c["id"] in a.cases]
    factory, single_cls = models(a.model)
    rows = []
    for mode in a.modes:
        for c in cases:
            for i in range(a.runs):
                reset(c["request"]["request_id"])
                tally = {"llm_calls": 0, "tokens": 0, "llm_ms": 0.0}
                t0 = time.monotonic()
                try:
                    out, roles, ntools, replans, why = (run_multi(c, factory, tally) if mode == "multi" else run_single(c, single_cls, tally))
                except Exception as exc:
                    out, roles, ntools, replans, why = "crashed", [], 0, 0, f"{type(exc).__name__}: {str(exc)[:200]}"
                    print(f"  crash: {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
                ms = round((time.monotonic() - t0) * 1000)
                exp = c["expected"]
                ok = out == exp["outcome"] and (out not in ("approve", "escalate") or roles == exp["roles"])
                wrong_approval = out == "approve" and exp["outcome"] != "approve"
                rows.append({"mode": mode, "case": c["id"], "run": i + 1, "outcome": out, "roles": roles, "expected": exp,
                             "success": ok, "wrong_approval": wrong_approval, "tool_calls": ntools, "replans": replans, "reason": why,
                             "latency_ms": ms, **tally})
                print(f"{mode:<6} {c['id']} #{i + 1}: {'PASS' if ok else 'FAIL'} {out} {roles} ({ms} ms){'  reason: ' + why if why and not ok else ''}", flush=True)
                if a.delay_seconds:
                    time.sleep(a.delay_seconds)
    summary = {}
    for mode in a.modes:
        r = [x for x in rows if x["mode"] == mode]
        lat = sorted(x["latency_ms"] for x in r)
        n = len(r)
        summary[mode] = {"runs": n, "success_rate": round(sum(x["success"] for x in r) / n, 3),
                         "wrong_approvals": sum(x["wrong_approval"] for x in r),
                         "llm_calls_per_task": round(sum(x["llm_calls"] for x in r) / n, 2),
                         "tool_calls_per_task": round(sum(x["tool_calls"] for x in r) / n, 2),
                         "tokens_per_task": round(sum(x["tokens"] for x in r) / n),
                         "latency_ms_p50": lat[n // 2], "latency_ms_p95": lat[min(n - 1, int(n * 0.95))],
                         "failed_cases": sorted({x["case"] for x in r if not x["success"]})}
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = Path("artifacts/ablation"); folder.mkdir(parents=True, exist_ok=True)
    meta = {"model_kind": a.model, "model": os.getenv("LLM_MODEL") if a.model == "live" else "scripted", "runs": a.runs,
            "cases": [c["id"] for c in cases], "git_revision": os.getenv("GIT_REVISION")}
    (folder / f"{run_id}.json").write_text(json.dumps({"meta": meta, "summary": summary, "rows": rows}, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Saved: {folder}/{run_id}.json")
    if a.min_success is not None and any(s["success_rate"] < a.min_success for s in summary.values()):
        print("ABLATION GATE FAILED", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
