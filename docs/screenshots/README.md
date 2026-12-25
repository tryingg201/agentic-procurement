# Monitoring screenshots (C10)

Taken on the team laptop on 2026-12-19 during the first real `docker compose up --build` and the 320-session
simulator run (fault-storm phase between sessions 180 and 250).

| File | Shows |
|---|---|
| `prometheus-target-up.png` | Prometheus scraping the OpenTelemetry collector: target `otel-collector:8889` UP |
| `alerts-1-firing-1-pending.png` | Early in the fault storm: `PromptInjectionSpike` firing, `SlowLLMCalls` pending |
| `alerts-3-firing.png` | `HighToolErrorRate`, `SlowLLMCalls` and `PromptInjectionSpike` firing at the same time |
| `grafana-dashboard.png` | Dashboard "Procurement agents - overview": LLM latency p50/p95, tokens per minute by model, tool calls, tool latency, guard blocks, escalations by reason |

Note on `grafana-dashboard.png`: the large "retrieval: quarantined_policy" line in the guard panel was a false
positive found from this very screenshot; it is RCA-4 in `docs/rca.md` (fixed by scanning only model-visible
policy fields). After the fix, guard events count real injection attempts only.
