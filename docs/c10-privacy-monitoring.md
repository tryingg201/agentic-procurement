# C10 - Procurement privacy and monitoring

Scope: Procurement evaluation traces, local demo output, and offline monitoring evidence only. No Compliance code or production service was changed.

## What was already present

- The evaluation runner replaced exact environment secrets before saving run records; it did not cover general PII.
- The simulator exposes session, fault, crash, and latency metrics to Prometheus. Four alert rules and a Grafana dashboard already exist. The saved `evidence/alerts_firing.json` snapshot contains three firing alerts.
- The traffic simulator uses a fake model but its normal runner connects to the seeded procurement database. Its smoke mode still queries that database.

## Redaction and trace export

`app.procurement.privacy.redact_sensitive` returns a new structure. It masks common email/phone forms in text, sensitive values under identity/contact/credential field names, and configured environment secrets. The evaluation runner applies it after scoring and before persistence; the local demo and simulator apply it only to console output. `app.procurement.export_failing_traces` re-sanitizes strict-failing rows into `evidence/failing_traces/`.

The C9 judge request path additionally scrubs sensitive identifier values wherever they recur in the same request/response. Email matching allows sentence-ending punctuation after the address.

The sanitizer operates on log/export copies only. It does not rewrite the request, result used for scoring, tool inputs, or database records. PII recognition is best-effort: localized phone formats, names in unstructured text, unknown identifiers, and historical secrets no longer present in the environment may be missed. Key-based masking can also hide useful IDs in exported diagnostics. Production log sinks, retention, access control, and encryption are not covered.

Exported from the existing artifacts without editing them:

| Source | Strict-failure traces exported |
|---|---:|
| Gemini development artifact `20261219T141510872479Z` | 13 |
| Qwen artifact `20261219T173710364544Z` | 4 |

These are strict-pass failures (not all are task failures). Source `runs.jsonl` SHA-256 values were checked before and after export and remained unchanged. The exported JSONL files are scanned for email and phone patterns; the scan found none.

### Publication status of sanitized traces

The two sanitized exports in `evidence/failing_traces/` are suitable to track
as standalone offline evidence: 13 Gemini and 4 Qwen development records, all
verified against source rows with `strict_pass: false`. Both source artifacts
record `procurement-v2`. The exports include score fields and event/result
text; `strict_pass: false` is not equivalent to task failure and must not be
presented as a task-success metric or production result.

`evidence/c9/publication/evidence_manifest.json` records the SHA-256 hashes,
source artifact IDs, prompt versions, and record counts for the exports and
their source files. The raw source artifacts remain local-only and ignored by
Git. Their hashes provide provenance, not reconstruction: exact re-export
requires those local `runs.jsonl` files. The sanitized export contents are
available without them, but the exporter is not reproducible from an
artifact-free checkout.

## Drift thresholds and offline shadow/canary evidence

The deterministic drift checker uses these proposed thresholds:

- Task-success rate drops by at least 10 percentage points.
- Escalation rate increases by at least 10 percentage points, or exceeds 20% (aligned with the existing Prometheus `HighEscalationRate` alert).
- Mean run latency increases by at least 50% relative to baseline.

The offline demo reads the 50 ordinary runs in the saved Gemini development artifact as baseline and the existing simulator alert snapshot as simulated candidate evidence. Baseline task success was 100%, escalation rate 10%, and mean latency 19,390.86 ms. The saved simulator escalation signal was 30.769%; that is a 20.769-point increase, so drift is detected. No candidate success or latency metric is available in that snapshot, so those comparisons are unassessed.

The shadow report records the comparison with `candidate_decision_applied: false`. The canary gate returns `hold`; `deployment_performed` is always false. These are offline demonstrations over saved evaluation/simulator evidence, **not** a production shadow, live canary, or new simulator run. No LLM/API or database was contacted for these demonstrations.

## Reproduction

Run from the repository root in Windows PowerShell:

```powershell
python -m unittest discover -s tests\procurement -p "test_privacy.py" -v
python -m unittest discover -s tests\procurement -p "test_monitoring.py" -v
python -m app.simulator.monitoring_demo --mode both
python -m app.procurement.export_failing_traces --artifact artifacts\procurement\20261219T141510872479Z --artifact artifacts\procurement\20261219T173710364544Z --output-dir evidence\c10-replay
```

The monitoring unit tests use `tests\procurement\fixtures\monitoring_metrics.json`, a tracked synthetic fixture, and temporary generated inputs. They do not require ignored evaluation artifacts. The standalone monitoring demo still reads the local saved evaluation artifact and alert snapshot.

The exporter uses exclusive file creation to preserve prior evidence. To repeat it, choose a new `--output-dir`; do not overwrite the existing exports. The ordinary `app.simulator.run_sessions` command is not an offline demo: it needs the seeded database even though it uses a fake model.

## Verification results

On 2026-12-19, the PII/export tests passed (3), the drift/shadow/canary tests passed (4), and the offline evaluation regression suite passed (21). The C9 regression adds a terminal-punctuation email case; the privacy test module now passes 4 tests. Python compilation and `git diff --check` passed. The two actual exports contain 13 and 4 strict-failure rows respectively; the source trace hashes were unchanged and the email/phone scan was clean. No API calls or production deployment were performed.

## Remaining C10 gaps

- No production shadow/canary deployment, traffic routing, rollback automation, or production baseline.
- Thresholds are initial operational guardrails, not statistically calibrated drift limits; the saved simulator snapshot provides only an escalation signal.
- Redaction is pattern/key based, not a complete PII detector; add retention/access controls and review any production log sinks before deployment.
- The saved alert evidence is historical simulated evidence, not a newly reproduced live monitoring run.
