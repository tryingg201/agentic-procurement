# End-to-End Integration Demo

## Execution context

- Date: 2026-12-20
- Branch: integration/final
- Tested revision: b6aaa8e
- Compose project: procurement-demo
- Model mode: scripted
- Database: isolated PostgreSQL 16
- Live LLM API calls: 0
- Result: PASS for the tested scenario

## Scenario

A Demo Tech Engineer requests 10 laptops with a maximum
budget of EGP 180,000 and a delivery deadline of 2026-12-23.

The procurement agent proposes:

| Source | Quantity | Unit price (EGP) |
|---|---:|---:|
| Inventory: inv-laptop | 4 | 0 |
| Supplier: lap-a v1 | 6 | 24,000 |

Total: EGP 144,000.
Remaining request budget: EGP 36,000.

The compliance agent approves the plan subject to
manager approval.

The Engineering Manager approves the request through
the Approvals inbox. The engineer then places the order.

## Verified outcomes

| Check | Result |
|---|---|
| Docker services running | PASS |
| Streamlit UI accessible | PASS |
| Procurement plan generated | PASS |
| Requested quantity fulfilled | PASS |
| Request budget respected | PASS |
| Compliance decision generated | PASS |
| Human approval recorded | PASS |
| Workflow state updated | PASS |
| Purchase order persisted | PASS |
| Order lines persisted | PASS |
| Audit trail displayed | PASS |

## Database evidence

- Organization: tech-demo
- Request: req-ui-3e7f8c83
- Approval: apr-6d0645d1bd8a
- Purchase order: po-acbddccf02af
- Total minor units: 14400000
- Purchase order records: 1
- Order lines: 2

## Audit sequence

guard -> procurement -> compliance -> human_approval -> order

All five nodes completed successfully.
The procurement node recorded three tool calls.

## Evidence files

- docker_services.txt: running service status.
- purchase_order.csv: database query export.
- purchase_order_lines.csv: database query export.
- audit_trail.json: manually transcribed UI audit events.

## Reproduction environment

The demo used a separate Compose project with a temporary
local override:

- PostgreSQL host port: 5545
- Grafana host port: 3001
- Streamlit host port: 8501
- UI_MODEL: scripted
- LLM_PROVIDER: ollama

Simulators were not started during this demonstration.

## Limitations

This demonstration verifies functional integration for
one scripted scenario, not live LLM quality.

It does not independently establish authorization
enforcement, duplicate-order prevention, restart recovery,
or performance under load.

The displayed confidence of 100% reflects observable
checks, not calibrated model accuracy.

The audit JSON was manually transcribed from the UI.
Database CSV files were exported using read-only queries.

The manager inbox displayed EGP 200,000 as budget left,
while the request budget was EGP 180,000. The distinction
between these values was not independently verified.

Five-person usability testing and manual baseline
measurements are separate activities.
