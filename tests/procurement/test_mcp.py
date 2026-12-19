"""Real stdio MCP integration tests; require the local seeded DB, no LLM key."""
import asyncio
import unittest
from app.procurement.mcp_client import connect_procurement
from app.procurement.tools import AuthContext, TOOL_INPUTS

class MCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_discovery_and_sync_agent_bridge(self):
        ctx = AuthContext(organization_id="tech-demo", user_id="tech-employee")
        async with connect_procurement(ctx) as client:
            self.assertEqual(set(client.tool_schemas()), set(TOOL_INPUTS))
            result = await asyncio.to_thread(client.execute, "check_inventory", {"product_id":"laptop"})
            self.assertTrue(result.ok)
            self.assertEqual(result.data["quantity_available"], 4)
            offer = await client.execute_async("get_supplier_offer", {"offer_id":"lap-a"})
            self.assertEqual(offer.data["delivery_date"], "2026-12-20")

    async def test_scope_and_rejection(self):
        ctx = AuthContext(organization_id="bank-demo", user_id="bank-employee")
        async with connect_procurement(ctx) as client:
            result = await client.execute_async("check_inventory", {"product_id":"laptop"})
            self.assertEqual(result.data["quantity_available"], 0)
            override = await client.execute_async("check_inventory", {"product_id":"laptop","organization_id":"tech-demo"})
            self.assertEqual(override.error.code, "INVALID_ARGUMENT")
            forbidden = await client.execute_async("create_purchase_order", {})
            self.assertEqual(forbidden.error.code, "FORBIDDEN")
            raw = await client.session.call_tool("check_inventory", {"product_id":"laptop","organization_id":"tech-demo"})
            self.assertTrue(raw.isError or '"ok":false' in raw.content[0].text.replace(" ", ""))
            missing = await client.execute_async("check_inventory", {"product_id":"monitor"})
            self.assertEqual(missing.error.code, "NOT_FOUND")

    async def test_user_history_isolation(self):
        ctx = AuthContext(organization_id="tech-demo", user_id="other-user")
        async with connect_procurement(ctx) as client:
            result = await client.execute_async("retrieve_purchase_history", {"product_id":"laptop"})
            self.assertTrue(result.ok)
            self.assertEqual(result.data, [])
