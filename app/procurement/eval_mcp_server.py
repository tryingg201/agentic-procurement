"""Dedicated test-only stdio server for one real DB transient retry."""
import asyncio
import json
import os
from pathlib import Path
import threading
import psycopg
from app.procurement.mcp_server import serve
from app.procurement.tools import AuthContext, ProcurementTools

class RetryProbe(ProcurementTools):
    def __init__(self, context, event_file):
        super().__init__(context)
        self.event_file = Path(event_file)
        self.local = threading.local()
        self.first_inventory_claimed = False
        self.lock = threading.Lock()

    def emit(self, event):
        with self.event_file.open("a", encoding="utf-8") as log:
            log.write(json.dumps(event) + "\n")

    def execute(self, name, parameters=None):
        with self.lock:
            self.local.probe = name=="check_inventory" and not self.first_inventory_claimed
            if self.local.probe:
                self.first_inventory_claimed = True
        self.local.attempt = 0
        try:
            return super().execute(name, parameters)
        finally:
            self.local.probe = False

    def _query_once(self, sql, params):
        if getattr(self.local, "probe", False):
            self.local.attempt += 1
            self.emit({"event":"db_attempt","tool":"check_inventory","attempt":self.local.attempt})
            if self.local.attempt == 1:
                self.emit({"event":"fault","target":"database_query","tool":"check_inventory"})
                raise psycopg.OperationalError("Injected transient connection failure")
        return super()._query_once(sql, params)

async def main():
    ctx = AuthContext(organization_id=os.environ["MCP_ORGANIZATION_ID"],
                      user_id=os.environ["MCP_USER_ID"])
    await serve(RetryProbe(ctx, os.environ["MCP_EVAL_RETRY_LOG"]))

if __name__ == "__main__":
    asyncio.run(main())
