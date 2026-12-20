"""Deterministic stand-in for the single agent's LLM (CI/pipeline check only, not LLM quality).

Phase 1 delegates to the scripted procurement model and turns its final plan into a
propose_plan call; phase 2 delegates to the scripted compliance model on the accepted plan.
"""
from __future__ import annotations

import json
import uuid

from app.compliance.scripted import OracleComplianceModel
from simulator.scripted_procurement import ScriptedProcurementModel


class ScriptedSingleModel:
    provider, model = "scripted", "oracle-single-v1"

    def __init__(self):
        self.p, self.c = ScriptedProcurementModel(), OracleComplianceModel()

    def chat(self, messages, tools):
        payload = json.loads(messages[1]["content"])
        names, accepted_at, plan = {}, None, None
        for i, m in enumerate(messages):
            if m.get("role") == "assistant":
                for c in m.get("tool_calls") or []:
                    names[c["id"]] = (c["function"]["name"], json.loads(c["function"]["arguments"] or "{}"))
            elif m.get("role") == "tool" and names.get(m.get("tool_call_id"), ("",))[0] == "propose_plan":
                if json.loads(m["content"])["ok"]:
                    accepted_at, plan = i, names[m["tool_call_id"]][1]["plan"]
        if plan is None:
            msg, tel = self.p.chat(messages, tools)
            if msg.get("tool_calls"):
                return msg, tel
            obj = json.loads(msg["content"])
            if obj.get("status") == "plan_proposed":
                call = {"id": uuid.uuid4().hex[:12], "type": "function",
                        "function": {"name": "propose_plan", "arguments": json.dumps({"plan": obj["plan"]})}}
                return {"content": "", "tool_calls": [call]}, tel
            return msg, tel
        comp_msgs = [messages[0], {"role": "user", "content": json.dumps({**payload, "plan": plan})}] + messages[accepted_at + 1:]
        return self.c.chat(comp_msgs, tools)
