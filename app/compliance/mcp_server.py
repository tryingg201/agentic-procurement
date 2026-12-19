"""MCP stdio service for compliance tools; one trusted identity, request and plan per subprocess."""
import asyncio
import json
import os

from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from app.compliance.tools import DESCRIPTIONS, AuthContext, ComplianceTools
from app.shared.contracts import ProcurementPlan, PurchaseRequest


def registry_from_env():
    context = AuthContext(organization_id=os.environ["MCP_ORGANIZATION_ID"], user_id=os.environ["MCP_USER_ID"])
    request = PurchaseRequest.model_validate(json.loads(os.environ["MCP_REQUEST_JSON"]))
    plan_raw = os.environ.get("MCP_PLAN_JSON")
    plan = ProcurementPlan.model_validate(json.loads(plan_raw)) if plan_raw else None
    return ComplianceTools(context, request, plan, dry_run=os.environ.get("MCP_DRY_RUN") == "1")


async def serve(registry):
    server = Server("compliance-tools")

    @server.list_tools()
    async def list_tools():
        return [Tool(name=n, description=DESCRIPTIONS[n], inputSchema=s) for n, s in registry.tool_schemas().items()]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict):
        result = await asyncio.to_thread(registry.execute, name, arguments)
        return [TextContent(type="text", text=result.model_dump_json())]

    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(serve(registry_from_env()))
