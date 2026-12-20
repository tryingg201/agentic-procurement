"""Dashboard as code: generates monitoring/grafana/dashboards/agents.json.
python monitoring/build_dashboard.py
"""
import json
from pathlib import Path

PROM, LOKI, TEMPO = {"type": "prometheus", "uid": "prom"}, {"type": "loki", "uid": "loki"}, {"type": "tempo", "uid": "tempo"}
_id = 0

def panel(title, targets, x, y, w=8, h=8, kind="timeseries", unit=None, ds=PROM, **extra):
    global _id
    _id += 1
    p = {"id": _id, "type": kind, "title": title, "datasource": ds, "gridPos": {"x": x, "y": y, "w": w, "h": h},
         "targets": [{"refId": chr(65 + i), "datasource": ds, **t} for i, t in enumerate(targets)]}
    if unit:
        p["fieldConfig"] = {"defaults": {"unit": unit}, "overrides": []}
    p.update(extra)
    return p

def q(expr, legend=""):
    return {"expr": expr, "legendFormat": legend}

panels = [
    panel("Sessions per minute by outcome", [q("sum by (outcome) (rate(agent_sessions_total[1m])) * 60", "{{outcome}}")], 0, 0),
    panel("Tool error rate", [q('sum(rate(agent_tool_calls_total{ok="false"}[2m])) / clamp_min(sum(rate(agent_tool_calls_total[2m])), 1e-9)', "error rate")],
          8, 0, unit="percentunit"),
    panel("Firing alerts", [], 16, 0, kind="alertlist", ds=None,
          options={"alertListOptions": {}, "showOptions": "current", "maxItems": 20, "stateFilter": {"firing": True, "pending": True},
                   "datasource": "Prometheus", "alertInstanceLabelFilter": "", "groupMode": "default"}),
    panel("LLM latency p50 / p95", [q("histogram_quantile(0.5, sum by (le) (rate(agent_llm_latency_ms_bucket[2m])))", "p50"),
                                    q("histogram_quantile(0.95, sum by (le) (rate(agent_llm_latency_ms_bucket[2m])))", "p95")], 0, 8, unit="ms"),
    panel("Tokens per minute by model", [q("sum by (model, type) (rate(agent_llm_tokens_total[1m])) * 60", "{{model}} {{type}}")], 8, 8),
    panel("Tool calls by tool and result", [q("sum by (tool, error_code) (rate(agent_tool_calls_total[2m]))", "{{tool}} {{error_code}}")], 16, 8),
    panel("Tool latency p95 by tool", [q("histogram_quantile(0.95, sum by (le, tool) (rate(agent_tool_latency_ms_bucket[2m])))", "{{tool}}")], 0, 16, unit="ms"),
    panel("Guard blocks and quarantines", [q("sum by (label, source) (increase(agent_guard_blocks_total[5m]))", "{{source}}: {{label}}")], 8, 16),
    panel("Escalations by reason", [q("sum by (reason, agent) (increase(agent_escalations_total[5m]))", "{{agent}}: {{reason}}")], 16, 16),
    panel("Human approval decisions", [q("sum by (decision, role) (increase(agent_approval_decisions_total[5m]))", "{{role}} {{decision}}")], 0, 24),
    panel("Input drift (PSI vs. reference)", [q("max by (feature) (agent_drift_psi)", "{{feature}}")], 8, 24,
          fieldConfig={"defaults": {"thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "red", "value": 0.2}]}},
                       "overrides": []}),
    panel("Session duration p95", [q("histogram_quantile(0.95, sum by (le) (rate(agent_session_duration_ms_bucket[2m])))", "p95")], 16, 24, unit="ms"),
    panel("Warnings and escalations (Loki)", [{"expr": '{service_name="procurement-agents"} | severity_text=~"WARN|ERROR"', "queryType": "range"}],
          0, 32, w=12, h=10, kind="logs", ds=LOKI),
    panel("Recent traces (Tempo)", [{"queryType": "traceql", "query": '{resource.service.name="procurement-agents" && name="session"}', "limit": 20}],
          12, 32, w=12, h=10, kind="table", ds=TEMPO),
]

dash = {"uid": "agents-overview", "title": "Procurement agents - overview", "schemaVersion": 39, "version": 1, "editable": False,
        "refresh": "10s", "time": {"from": "now-30m", "to": "now"}, "tags": ["agents", "capstone"], "panels": panels}
out = Path(__file__).parent / "grafana" / "dashboards" / "agents.json"
out.write_text(json.dumps(dash, indent=2), encoding="utf-8")
print(f"wrote {out} ({len(panels)} panels)")
