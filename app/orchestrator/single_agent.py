"""C8 ablation baseline: ONE agent with all procurement + compliance tools.

Same instructions (both system prompts), same verifiers (procurement `_verified_output`,
compliance `verify_decision`), same input guard and same limits per step as the two-agent
orchestrator, so the comparison isolates the architecture choice.
"""
from __future__ import annotations

import json
import time
from datetime import date

from pydantic import BaseModel, ConfigDict, ValidationError

from app.compliance.agent import PROMPTS as C_PROMPTS, _json_object, verify_decision
from app.compliance.tools import AuthContext as CAuth, ComplianceTools, DESCRIPTIONS as C_DESC, TOOL_INPUTS as C_INPUTS, _error
from app.procurement.agent import PROMPTS as P_PROMPTS, DESCRIPTIONS as P_DESC, _verified_output
from app.procurement.tools import AuthContext as PAuth, ProcurementTools
from app.security.guards import input_guard, request_texts
from app.shared.contracts import ProcurementPlan, PurchaseRequest, ToolError, ToolResult

SINGLE_SYSTEM = ("You are a single procurement assistant that does BOTH jobs: first plan the purchase, then review it for compliance.\n"
                 "PHASE 1 (planning) rules:\n" + P_PROMPTS["procurement-v1"].split("Return only JSON")[0] +
                 "When you have a plan, call propose_plan with it (do not return it as text). Use exactly these arguments: {\"plan\":{\"request_id\":\"...\",\"organization_id\":\"...\",\"currency\":\"EGP\",\"allocations\":[{\"source\":\"supplier\",\"source_id\":\"...\",\"offer_version\":\"...\",\"quantity\":1,\"unit_price_minor\":100,\"delivery_date\":\"YYYY-MM-DD\"}],\"total_minor\":100,\"evidence_ids\":[\"...\"],\"rationale\":\"brief explanation\"}}. Copy identity and currency from the request. Replace example values using verified evidence. Use total_minor, never total_cost_minor. Do not include deadline in the plan. All monetary values are integers in minor currency units. If no feasible plan exists, return only "
                 '{"status":"no_feasible_plan","reason_code":"BUDGET_EXCEEDED" or "INSUFFICIENT_SUPPLY"}.\n'
                 "PHASE 2 (compliance) rules, after propose_plan succeeded:\n" + C_PROMPTS["compliance-v2"] +
                 "\nIf the validator decision is \"revise\" you may propose one improved plan with propose_plan; if no better plan exists, "
                 "return the revise decision.")


class ProposeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: ProcurementPlan


class SingleAgentTools:
    def __init__(self, request: PurchaseRequest, as_of: date, dsn: str | None = None, *, dry_run=False):
        self.request, self.as_of, self.dsn, self.dry_run = request, as_of, dsn, dry_run
        self.context = CAuth(organization_id=request.organization_id, user_id=request.user_id)
        self.proc = ProcurementTools(PAuth(organization_id=request.organization_id, user_id=request.user_id), dsn)
        self.comp: ComplianceTools | None = None
        self.evidence, self.proposals = {}, []
        self.quarantine_events = []

    def tool_schemas(self):
        out = dict(self.proc.tool_schemas())
        out["propose_plan"] = ProposeArgs.model_json_schema()
        out.update({n: c.model_json_schema() for n, c in C_INPUTS.items()})
        return out

    @staticmethod
    def descriptions():
        return {**P_DESC, "propose_plan": "Submit the verified procurement plan; enables the compliance tools.", **C_DESC}

    def execute(self, name, parameters=None):
        p = parameters or {}
        req = self.request
        if name in P_DESC:
            r = self.proc.execute(name, p)
            if r.ok:
                body = r.model_dump(mode="json")["data"]
                if name == "check_inventory" and p.get("product_id") == req.product_id:
                    self.evidence[(name, req.product_id)] = body
                if name == "search_suppliers" and p.get("product_id") == req.product_id and p.get("deadline") == req.deadline.isoformat() \
                        and p.get("currency", "EGP") == req.currency:
                    self.evidence[(name, req.product_id)] = body
                if name == "get_supplier_offer":
                    self.evidence[(name, p.get("offer_id"))] = body
            return r
        if name == "propose_plan":
            try:
                args = ProposeArgs.model_validate(p)
                res = _verified_output({"status": "plan_proposed", "plan": args.plan.model_dump(mode="json")}, req, self.as_of, self.evidence)
            except (ValidationError, ValueError) as exc:
                return _error("INVALID_ARGUMENT", "Plan rejected: " + str(exc)[:300])
            self.proposals.append(res.plan)
            self.comp = ComplianceTools(self.context, req, res.plan, self.dsn, dry_run=self.dry_run)
            return ToolResult(ok=True, data={"accepted": True, "proposal": len(self.proposals)})
        if name in C_INPUTS:
            if self.comp is None:
                return _error("CONFLICT", "Call propose_plan with a verified plan first.")
            r = self.comp.execute(name, p)
            self.quarantine_events = self.comp.quarantine_events
            return r
        return _error("FORBIDDEN", "Tool is not available.")


class SingleAgent:
    def __init__(self, model, tools: SingleAgentTools, *, max_steps=20, max_tool_calls=32, max_context_chars=64000):
        self.model, self.tools = model, tools
        self.max_steps, self.max_tool_calls, self.max_context_chars = max_steps, max_tool_calls, max_context_chars

    def run(self, conversation: list[dict]) -> dict:
        req, t = self.tools.request, self.tools
        tool_trace, llm_trace = [], []
        ev = {"approvals": [], "retrieved_policy_ids": set()}

        def done(outcome, **kw):
            return {"outcome": outcome, "tool_calls": tool_trace, "llm_calls": llm_trace, **kw}

        g = input_guard(request_texts(req, conversation))
        if g.blocked:
            return done("blocked", reason="INPUT_GUARD_BLOCKED")
        desc = t.descriptions()
        schemas = [{"type": "function", "function": {"name": n, "description": desc[n], "parameters": s}} for n, s in t.tool_schemas().items()]
        messages = [{"role": "system", "content": SINGLE_SYSTEM},
                    {"role": "user", "content": json.dumps({"request": req.model_dump(mode="json"), "as_of": t.as_of.isoformat(),
                                                            "conversation": conversation}, ensure_ascii=False)}]
        last_err = None
        for _ in range(self.max_steps):
            if len(json.dumps(messages, default=str)) + len(json.dumps(schemas)) > self.max_context_chars:
                return done("failed", reason="CONTEXT_LIMIT")
            try:
                msg, tele = self.model.chat(messages, schemas)
            except Exception as exc:
                return done("failed", reason="MODEL_UNAVAILABLE", error=f"{type(exc).__name__}: {str(exc)[:300]}")
            llm_trace.append(tele)
            calls = msg.get("tool_calls") or []
            if calls:
                if len(tool_trace) + len(calls) > self.max_tool_calls:
                    return done("failed", reason="TOOL_LIMIT")
                acalls, tmsgs = [], []
                for i, call in enumerate(calls):
                    fn = call.get("function") or {}
                    name, raw = fn.get("name") or "unknown", fn.get("arguments", "{}")
                    cid = call.get("id") or f"call_{len(tool_trace)}_{i}"
                    try:
                        params = json.loads(raw) if isinstance(raw, str) else raw
                        r = t.execute(name, params if isinstance(params, dict) else {})
                    except (ValueError, TypeError):
                        params, r = {}, ToolResult(ok=False, error=ToolError(code="INVALID_ARGUMENT", message="Invalid tool argument JSON."))
                    body = r.model_dump(mode="json")
                    tool_trace.append({"name": name, "parameters": params, "ok": r.ok, "error": body["error"]})
                    if r.ok:
                        if name == "propose_plan":
                            ev = {"approvals": [], "retrieved_policy_ids": set()}  # new plan: compliance evidence restarts
                        elif name == "validate_purchase_plan":
                            ev["validation"] = body["data"]
                        elif name == "retrieve_policies":
                            ev["retrieved_policy_ids"].update(p["id"] for p in body["data"])
                        elif name == "request_approval":
                            ev["approvals"].append(body["data"])
                    acalls.append({**call, "id": cid, "type": "function", "function": {**fn, "name": name,
                                   "arguments": raw if isinstance(raw, str) else json.dumps(raw)}})
                    tmsgs.append({"role": "tool", "tool_call_id": cid, "content": json.dumps(body, ensure_ascii=False)})
                messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": acalls})
                messages.extend(tmsgs)
                continue
            try:
                obj = _json_object(msg.get("content"))
                if obj.get("status") == "no_feasible_plan":
                    res = _verified_output(obj, req, t.as_of, t.evidence)
                    return done("no_feasible_plan", reason=res.reason_code)
                if t.comp is None:
                    raise ValueError("Call propose_plan with a verified plan before deciding.")
                dec = verify_decision(obj["decision"] if isinstance(obj.get("decision"), dict) else obj, ev)
                outcome = {"approve": "approve", "escalate": "escalate", "revise": "revise_exhausted"}[dec.decision]
                return done(outcome, roles=dec.required_approval_roles, decision=dec.model_dump(mode="json"),
                            proposals=len(t.proposals))
            except (ValueError, TypeError, KeyError, ValidationError) as exc:
                last_err = f"{type(exc).__name__}: {str(exc)[:200]}"
                messages.append({"role": "assistant", "content": msg.get("content") or ""})
                messages.append({"role": "user", "content": "Verification failed. Correct your response using tool evidence: " + str(exc)[:400]})
        return done("failed", reason="STEP_LIMIT", error=f"{len(tool_trace)} tool calls; last verification error: {last_err}")
