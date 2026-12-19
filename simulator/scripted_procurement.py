"""Deterministic stand-in for the procurement LLM, used only by the traffic simulator.

It drives the real ProcurementAgent loop and tools (so tools, verifier, telemetry and
faults are exercised) by issuing the intended tool sequence. Not evidence of LLM quality.
"""
from __future__ import annotations

import json
import uuid


def _call(name, args):
    return {"id": uuid.uuid4().hex[:12], "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def _history(messages):
    pending, out = {}, []
    for m in messages:
        if m.get("role") == "assistant":
            for c in m.get("tool_calls") or []:
                pending[c["id"]] = (c["function"]["name"], json.loads(c["function"]["arguments"] or "{}"))
        elif m.get("role") == "tool" and m.get("tool_call_id") in pending:
            n, a = pending[m["tool_call_id"]]
            out.append((n, a, json.loads(m["content"])))
    return out


class ScriptedProcurementModel:
    provider, model = "scripted", "oracle-procurement-v1"

    def _t(self):
        return {"provider": self.provider, "model": self.model, "latency_ms": 0,
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}

    def chat(self, messages, tools):
        p = json.loads(messages[1]["content"])
        req, as_of = p["request"], p["as_of"]
        ok, fails = {}, {}
        for name, args, body in _history(messages):
            if body["ok"]:
                ok.setdefault(name, []).append((args, body["data"]))
            else:
                fails[name] = fails.get(name, 0) + 1
        if "check_inventory" not in ok:
            if fails.get("check_inventory", 0) >= 2:
                return self._final({"status": "no_feasible_plan", "reason_code": "INSUFFICIENT_SUPPLY"})
            return {"content": "", "tool_calls": [_call("check_inventory", {"product_id": req["product_id"]})]}, self._t()
        inv = ok["check_inventory"][-1][1]
        stock = min(req["quantity"], inv["quantity_available"])
        need = req["quantity"] - stock
        offers = []
        if need:
            if "search_suppliers" not in ok:
                if fails.get("search_suppliers", 0) >= 2:
                    return self._final({"status": "no_feasible_plan", "reason_code": "INSUFFICIENT_SUPPLY"})
                return {"content": "", "tool_calls": [_call("search_suppliers", {"product_id": req["product_id"], "deadline": req["deadline"],
                                                                             "currency": req["currency"]})]}, self._t()
            offers = ok["search_suppliers"][-1][1]
        chosen, total, left = [], 0, need
        for o in sorted(offers, key=lambda x: (x["unit_price_minor"], x["delivery_date"], x["offer_id"])):
            if left <= 0:
                break
            take = min(left, o["quantity_available"])
            chosen.append((o, take))
            total += take * o["unit_price_minor"]
            left -= take
        if left > 0:
            return self._final({"status": "no_feasible_plan", "reason_code": "INSUFFICIENT_SUPPLY"})
        if total > req["max_budget_minor"]:
            return self._final({"status": "no_feasible_plan", "reason_code": "BUDGET_EXCEEDED"})
        confirmed = {a["offer_id"] for a, _ in ok.get("get_supplier_offer", [])}
        for o, _ in chosen:
            if o["offer_id"] not in confirmed and fails.get("get_supplier_offer", 0) < 3:
                return {"content": "", "tool_calls": [_call("get_supplier_offer", {"offer_id": o["offer_id"]})]}, self._t()
        allocs = []
        if stock:
            allocs.append({"source": "inventory", "source_id": inv["inventory_id"], "offer_version": None, "quantity": stock,
                           "unit_price_minor": 0, "delivery_date": as_of})
        allocs += [{"source": "supplier", "source_id": o["offer_id"], "offer_version": o["version"], "quantity": q,
                    "unit_price_minor": o["unit_price_minor"], "delivery_date": o["delivery_date"]} for o, q in chosen]
        plan = {"request_id": req["request_id"], "organization_id": req["organization_id"], "currency": req["currency"],
                "allocations": allocs, "total_minor": total,
                "evidence_ids": [req["product_id"]] + [a["source_id"] for a in allocs],
                "rationale": "Inventory first, then the cheapest confirmed supplier offers."}
        return self._final({"status": "plan_proposed", "plan": plan})

    def _final(self, obj):
        return {"content": json.dumps(obj), "tool_calls": []}, self._t()
