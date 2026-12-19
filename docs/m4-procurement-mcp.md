# M4: Procurement MCP boundary

The default demo uses a separate MCP stdio subprocess. The client negotiates the session, discovers the five read-only tools via tools/list and invokes them via tools/call. The same Pydantic schemas and SQL validation from M2 remain authoritative. ToolResult JSON preserves failures. Database reads retain M2 retries and timeouts; client transport has a bounded read timeout. Identity is assigned by a trusted caller when launching the server, never by the LLM. The subprocess only receives database configuration and identity (not model API credentials). This is a local demo boundary, not production authentication or OS isolation.

Run from repository root after starting the DB:

    python -m pip install -r requirements-procurement.txt
    python -m unittest discover -s tests/procurement -p "test_mcp.py" -v
    python -m app.procurement.demo

Use --direct only to reproduce the legacy direct-tool baseline. The demo selects a mock identity via CLI; a real API must use authenticated identity instead. The procurement server does not expose order writes.

Protocol implementation: MCP Python SDK v1 (mcp>=1.12,<2), https://github.com/modelcontextprotocol/python-sdk. Integration tests require the seeded PostgreSQL fixture. No test claims until executed on the target environment.
