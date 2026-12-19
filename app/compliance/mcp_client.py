"""MCP transport adapter for the synchronous compliance agent (same design as procurement)."""
import asyncio
import os
import sys
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import asynccontextmanager
from datetime import timedelta

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import ValidationError

from app.compliance.tools import TOOL_INPUTS, AuthContext, _error, validation_message
from app.shared.contracts import ProcurementPlan, PurchaseRequest, ToolResult


class MCPComplianceTools:
    def __init__(self, context, session, loop, schemas):
        self.context, self.session, self.loop, self.schemas = context, session, loop, schemas
        self.quarantine_events = []

    def tool_schemas(self):
        return self.schemas

    async def execute_async(self, name, parameters=None):
        if name not in self.schemas or name not in TOOL_INPUTS:
            return _error("FORBIDDEN", "Tool is not available.")
        try:
            args = TOOL_INPUTS[name].model_validate({} if parameters is None else parameters)
        except ValidationError as exc:
            return _error("INVALID_ARGUMENT", validation_message(exc))
        try:
            response = await self.session.call_tool(name, args.model_dump(mode="json"))
            if response.isError or len(response.content) != 1 or response.content[0].type != "text":
                return _error("UNAVAILABLE", "Unexpected MCP result.")
            result = ToolResult.model_validate_json(response.content[0].text)
            if name == "retrieve_policies" and result.ok:
                self.quarantine_events += [{"policy_id": p["id"]} for p in result.data if p.get("quarantined")]
            return result
        except TimeoutError:
            return _error("TIMEOUT", "MCP call timed out.", retryable=True)
        except Exception:
            return _error("UNAVAILABLE", "MCP transport or result failed.", retryable=True)

    def execute(self, name, parameters=None):
        future = asyncio.run_coroutine_threadsafe(self.execute_async(name, parameters), self.loop)
        try:
            return future.result(timeout=25)
        except FutureTimeout:
            future.cancel()
            return _error("TIMEOUT", "MCP call exceeded deadline.", retryable=True)
        except Exception:
            return _error("UNAVAILABLE", "MCP transport failed.", retryable=True)


@asynccontextmanager
async def connect_compliance(context: AuthContext, request: PurchaseRequest, plan: ProcurementPlan | None,
                             *, dsn=None, dry_run=False):
    # Never pass LLM API keys to the tool subprocess.
    env = {k: os.environ[k] for k in ("DATABASE_URL", "PROCUREMENT_DB_PASSWORD", "PATH") if k in os.environ}
    if dsn:
        env["DATABASE_URL"] = dsn
    env.update(MCP_ORGANIZATION_ID=context.organization_id, MCP_USER_ID=context.user_id,
               MCP_REQUEST_JSON=request.model_dump_json(), MCP_DRY_RUN="1" if dry_run else "0")
    if plan is not None:
        env["MCP_PLAN_JSON"] = plan.model_dump_json()
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.compliance.mcp_server"], env=env)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=20)) as session:
            await session.initialize()
            response = await session.list_tools()
            schemas = {t.name: t.inputSchema for t in response.tools}
            if schemas != {n: c.model_json_schema() for n, c in TOOL_INPUTS.items()}:
                raise RuntimeError("Unexpected compliance MCP tool catalog.")
            yield MCPComplianceTools(context, session, asyncio.get_running_loop(), schemas)
