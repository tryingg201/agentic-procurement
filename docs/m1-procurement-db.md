# M1 — Procurement database

The procurement branch owns the SQL files under data/procurement. This is a temporary standalone PostgreSQL 16 instance so Alaa can work without waiting for Compliance. Fathy can develop independently against the shared ids below, then integrate his migrations after 001_schema.sql. No real credentials, supplier data or personal records are included.

## Schema
organizations, products, inventory, suppliers, supplier_offers, purchase_requests, purchase_orders, purchase_order_lines. Composite organization-scoped keys prevent cross-tenant foreign key links. This does not implement read authorization: backend tenant scoping and database access controls remain integration tasks. The user and approval foreign keys depend on Compliance schema and are not present yet. Only the eventual approved order service may write purchase orders; no order is executed or seeded in M1.

Fixture identities for Compliance: bank-demo / bank-employee and tech-demo / tech-employee. Shared entity and ID conventions are defined in docs/interfaces.md. Integer minor units (100 = 1 EGP). Dates are frozen at the benchmark reference date 2026-12-18; use the request deadline rather than current wall clock for fixture evaluation.

## Run in PowerShell
```powershell
$env:PROCUREMENT_DB_PASSWORD = [guid]::NewGuid().ToString()
docker compose -f compose.procurement.yml up -d --wait
docker compose -f compose.procurement.yml exec -T procurement-db psql -U procurement -d procurement -v ON_ERROR_STOP=1 -f /tests/m1_database.sql
```
Keep the same environment password if using the same database volume; the container initializes the password and SQL only on first startup. Set it locally rather than committing it. The test uses local container socket authentication. Fixtures are inserted idempotently without resetting changed data.

Inspect:
```powershell
docker compose -f compose.procurement.yml exec -T procurement-db psql -U procurement -d procurement -c "SELECT id, name, sector FROM organizations;"
docker compose -f compose.procurement.yml exec -T procurement-db psql -U procurement -d procurement -c "SELECT organization_id, id, quantity_available FROM inventory ORDER BY organization_id, id;"
```

Stop (keeps demo volume): docker compose -f compose.procurement.yml down.

## Fixture expectations
- Bank req-split: vendor A arrives too late; active B and C supply 12 + 8 units, total 588,000 EGP. Inactive vendor cannot be selected.
- Bank req-budget: one server in stock; required two additional units exceed request budget.
- Tech req-stock: four in stock, six needed, supplier A can supply six at total 144,000 EGP.
- Tech req-inventory: existing stock sufficient.
- Tech req-unavailable: only six switches available, ten requested; escalate or replan.

These are synthetic dataset expectations, not measured agent performance. Keep expected outcomes out of prompts. M1 SQL smoke tests are not the capstone's 50-case agent evaluations. The final compose file and real execution tests are later milestones.
