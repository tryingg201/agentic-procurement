# M2 — Procurement tools

Five scoped, read-only tool implementations in app/procurement/tools.py. All tool parameters use Pydantic; extra fields (including injected organization_id) are rejected. SQL uses bound parameters, organization scope and read-only transactions, connection/statement timeouts and a bounded retry on transient reads. AuthContext is trusted application input, not an authentication implementation. The future API must authenticate it. No order-creation tool is exposed to planning; it will be implemented only after the Compliance approval contract is integrated.

## Run on Windows from repository root

Use the same PowerShell terminal and password used to start M1. Do not generate a new password for an existing volume.

```powershell
python -m pip install -r requirements-procurement.txt
python -m unittest discover -s tests/procurement -p "test_tools.py" -v
```

The tests use the existing local M1 database on localhost:5433 and PROCUREMENT_DB_PASSWORD. If DATABASE_URL is set, it overrides the local connection configuration. Do not point tests at a production system.

Tests cover tenant-scoped inventory/offers/history, deadline/active supplier filtering, invalid parameters, forbidden write calls, retry and timeout responses. They are tool-level tests, not the C9 repeated model evaluations.

## Integration

Construct ProcurementTools(AuthContext(organization_id=..., user_id=...)) from verified session identity. Use execute(tool_name, validated_parameters) to return a ToolResult and tool_schemas() for JSON Schema definitions. Record actual effective scope, tool parameters, latency, errors and retry attempts in the later monitoring integration; do not include credentials or personal data in logs.

The next milestones will connect the LLM, MCP server, and orchestrator. Order creation and final access control remain unimplemented.
