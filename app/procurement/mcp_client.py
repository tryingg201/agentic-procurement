"""MCP transport adapter for the synchronous procurement agent."""
import asyncio
import os
import sys
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import asynccontextmanager
from datetime import timedelta
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import ValidationError
from app.procurement.tools import TOOL_INPUTS, AuthContext, _error
from app.shared.contracts import ToolResult

class MCPProcurementTools:
    def __init__(self, context, session, loop, schemas):
        self.context = context
        self.session = session
        self.loop = loop
        self.schemas = schemas

    def tool_schemas(self):
        return self.schemas

    async def execute_async(self, name, parameters=None):
        if name not in self.schemas or name not in TOOL_INPUTS:
            return _error("FORBIDDEN", "Tool is not available.")
        try:
            args = TOOL_INPUTS[name].model_validate({} if parameters is None else parameters)
        except ValidationError:
            return _error("INVALID_ARGUMENT", "Tool arguments failed validation.")
        try:
            response = await self.session.call_tool(name, args.model_dump(mode="json"))
            if response.isError:
                return _error("UNAVAILABLE", "MCP server rejected the call.")
            if len(response.content) != 1 or response.content[0].type != "text":
                return _error("UNAVAILABLE", "Unexpected MCP result.")
            return ToolResult.model_validate_json(response.content[0].text)
        except TimeoutError:
            return _error("TIMEOUT", "MCP call timed out.", retryable=True)
        except Exception:
            return _error("UNAVAILABLE", "MCP transport or result failed.", retryable=True)

    def execute(self, name, parameters=None):
        # Only called from the agent worker thread, not the session's event loop.
        future = asyncio.run_coroutine_threadsafe(
            self.execute_async(name, parameters), self.loop)
        try:
            return future.result(timeout=25)
        except FutureTimeout:
            future.cancel()
            return _error("TIMEOUT", "MCP call exceeded deadline.", retryable=True)
        except Exception:
            return _error("UNAVAILABLE", "MCP transport failed.", retryable=True)

@asynccontextmanager
async def connect_procurement(context: AuthContext, dsn=None, *, eval_retry_log=None):
    # SDK supplies basic subprocess environment; never pass LLM API keys.
    env = {key: os.environ[key] for key in ("DATABASE_URL", "PROCUREMENT_DB_PASSWORD")
           if key in os.environ}
    if dsn:
        env["DATABASE_URL"] = dsn
    env.update(MCP_ORGANIZATION_ID=context.organization_id, MCP_USER_ID=context.user_id)
    module = "app.procurement.mcp_server"
    if eval_retry_log is not None:
        # Only explicitly selected by the evaluation runner, never by model arguments.
        module = "app.procurement.eval_mcp_server"
        env["MCP_EVAL_RETRY_LOG"] = str(eval_retry_log)
    params = StdioServerParameters(
        command=sys.executable, args=["-m", module], env=env)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=20)) as session:
            await session.initialize()
            response = await session.list_tools()
            schemas = {tool.name: tool.inputSchema for tool in response.tools}
            expected = {name: cls.model_json_schema() for name, cls in TOOL_INPUTS.items()}
            if schemas != expected:
                raise RuntimeError("Unexpected procurement MCP tool catalog.")
            yield MCPProcurementTools(context, session, asyncio.get_running_loop(), schemas)
