# Integration of feature/procurement + feature/compliance

Branch `integration` merges both branches. Everything from both sides is kept; only duplicate infrastructure was
unified so that `docker compose up --build` starts ONE stack.

## What changed in procurement-branch files (please review, Yassin)

| File | Change | Why |
|---|---|---|
| `compose.yml` | Now the single compose file: db with procurement **and** compliance migrations, OTel collector, Tempo, Loki, Prometheus, Grafana, compliance simulator, and your simulator as service `procurement-simulator` (same command, port 8001). `docker-compose.yml` was removed. | Two compose files at the root: Docker picks `compose.yml` and silently ignores the other. |
| `compose.yml` db/grafana | Postgres uses trust auth on the private network (port bound to 127.0.0.1); Grafana anonymous admin on :3000. | One command with no `.env` needed; no passwords in git. |
| `monitoring/prometheus.yml`, `monitoring/alerts.yml` | Moved into `monitoring/prometheus/prometheus.yml` (new scrape job `procurement-simulator`) and `monitoring/prometheus/alerts.yml` (your 4 rules kept unchanged in group `procurement`). | One Prometheus, 10 alert rules. |
| `monitoring/grafana/provisioning/{datasources/ds.yml,dashboards/dash.yml}` | Removed; `datasources.yml`/`dashboards.yml` provision Prometheus (same name), Tempo and Loki. Your `procurement.json` dashboard is unchanged and loads. | Duplicate datasource/provider names break Grafana provisioning. |
| `Dockerfile` | Copies the whole repo, installs both requirement files + `prometheus-client`, non-root user. | Both simulators run from one image. |
| `app/procurement/llm.py` | Kept your User-Agent and HTTP error body; added optional `LLM_TIMEOUT_SECONDS`, `LLM_REASONING_EFFORT`, `LLM_EXTRA_BODY`, and removal of `<think>` blocks. Defaults unchanged. | Local Qwen models needed >60 s and "thinking" off. |
| `.github/workflows/ci.yml` | One workflow: gitleaks, all tests (pytest also runs your unittest tests), your fault-injection regression step, compliance eval/red-team/retrieval gates. | Single CI. |

## Verified on the merged tree (fresh database)

- `pytest -q tests`: 115 passed, 50 subtests passed (procurement + compliance).
- `python -m app.simulator.run_sessions --sessions 100 --fault-rate 0.3 --delay 0`: no crash, plans produced.
- Compliance eval gate, red-team gate (ASR 0), retrieval gate, compliance simulator: all pass.
- gitleaks: 80 commits, no leaks.
