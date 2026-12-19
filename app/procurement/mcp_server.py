"""MCP v1 stdio service; read-only, one trusted identity per subprocess."""
import asyncio
import os
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent
from app.procurement.agent import DESCRIPTIONS
from app.procurement.tools import AuthContext, ProcurementTools

async def main():
    context = AuthContext(
        organization_id=os.environ["MCP_ORGANIZATION_ID"],
        user_id=os.environ["MCP_USER_ID"],
    )
    await serve(ProcurementTools(context))

async def serve(registry):
    server = Server("procurement-read-tools")

    @server.list_tools()
    async def list_tools():
        return [Tool(name=name, description=DESCRIPTIONS[name], inputSchema=schema)
                for name, schema in registry.tool_schemas().items()]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict):
        result = await asyncio.to_thread(registry.execute, name, arguments)
        return [TextContent(type="text", text=result.model_dump_json())]

    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())

if __name__ == "__main__":
    asyncio.run(main())
