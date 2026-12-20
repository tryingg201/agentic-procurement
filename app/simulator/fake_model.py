"""Replay-based fake LLM for the traffic simulator. Calls real tools, builds the plan from real evidence."""
import json
from app.procurement.llm import ModelError

FAULTS = ["none", "http_429", "timeout", "bad_json", "loop", "db_down"]


def _call(step, i, name, args):
    return {"id": f"call_{step}_{i}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


def _payloads(messages):
    out = []
    for m in messages:
        if m.get("role") == "tool":
            try:
                body = json.loads(m.get("content") or "null")
            except Exception:
                continue
            if isinstance(body, dict) and body.get("ok"):
                out.append(body.get("data"))
    return out


class FakeModel:
    def __init__(self, request, as_of, fault="none"):
        self.req, self.as_of, self.fault = request, as_of, fault

    def _tele(self):
        return {"model": "fake-replay", "provider": "simulator", "latency_ms": 5,
                "usage": {"prompt_tokens": 800, "completion_tokens": 120, "total_tokens": 920}}

    def _tools(self, step, calls):
        return {"role": "assistant", "content": "", "tool_calls": calls}, self._tele()

    def chat(self, messages, tools):
        step = sum(1 for m in messages if m.get("role") == "assistant")
        r = self.req
        if self.fault == "http_429" and step == 0:
            raise ModelError("HTTP 429: RESOURCE_EXHAUSTED (simulated)")
        if self.fault == "timeout" and step == 1:
            raise ModelError("Model endpoint unavailable or returned an invalid response.")
        if self.fault == "loop":
            return self._tools(step, [_call(step, 0, "check_inventory", {"product_id": r.product_id})])
        if step == 0:
            return self._tools(step, [
                _call(step, 0, "check_inventory", {"product_id": r.product_id}),
                _call(step, 1, "search_suppliers", {"product_id": r.product_id,
                      "deadline": r.deadline.isoformat(), "currency": r.currency})])
        inv, offers = None, []
        for d in _payloads(messages):
            if isinstance(d, dict) and "inventory_id" in d:
                inv = d
            elif isinstance(d, list):
                offers = d
        need = r.quantity
        inv_take = min(inv["quantity_available"], need) if inv else 0
        need -= inv_take
        usable = sorted([o for o in offers if o["delivery_date"] <= r.deadline.isoformat()
                         and o["currency"] == r.currency], key=lambda o: o["unit_price_minor"])
        picks = []
        for o in usable:
            if need <= 0:
                break
            q = min(o["quantity_available"], need)
            picks.append((o, q))
            need -= q
        asked = sum(1 for m in messages if m.get("role") == "assistant" and m.get("tool_calls"))
        if picks and asked < 2:
            return self._tools(step, [_call(step, i, "get_supplier_offer", {"offer_id": o["offer_id"]})
                                      for i, (o, _) in enumerate(picks)])
        if self.fault == "bad_json":
            return {"role": "assistant", "content": "{not valid json"}, self._tele()
        if need > 0:
            out = {"status": "no_feasible_plan", "reason_code": "INSUFFICIENT_SUPPLY"}
        else:
            allocs, total = [], 0
            if inv_take:
                allocs.append({"source": "inventory", "source_id": inv["inventory_id"],
                               "quantity": inv_take, "unit_price_minor": 0,
                               "delivery_date": self.as_of})
            for o, q in picks:
                allocs.append({"source": "supplier", "source_id": o["offer_id"],
                               "offer_version": o["version"], "quantity": q,
                               "unit_price_minor": o["unit_price_minor"],
                               "delivery_date": o["delivery_date"]})
                total += q * o["unit_price_minor"]
            if total > r.max_budget_minor:
                out = {"status": "no_feasible_plan", "reason_code": "BUDGET_EXCEEDED"}
            else:
                ev = ([inv["inventory_id"]] if inv_take else []) + [o["offer_id"] for o, _ in picks]
                out = {"status": "plan_proposed", "plan": {
                    "request_id": r.request_id, "organization_id": r.organization_id,
                    "currency": r.currency, "allocations": allocs, "total_minor": total,
                    "evidence_ids": ev, "rationale": "Inventory first, then cheapest verified supplier offers."}}
        return {"role": "assistant", "content": json.dumps(out)}, self._tele()
