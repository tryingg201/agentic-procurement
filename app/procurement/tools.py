"""Read-only procurement tools; identity is assigned by the trusted backend."""
from __future__ import annotations

import os
import time
from datetime import date
from typing import Annotated, Any

import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from app.shared.contracts import ToolError, ToolResult

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]

class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")

class AuthContext(Args):
    """Construct from verified identity, never from model-generated arguments."""
    organization_id: Identifier
    user_id: Identifier

class NoArgs(Args):
    pass

class ProductArgs(Args):
    product_id: Identifier

class SearchArgs(ProductArgs):
    deadline: date
    currency: Currency = "EGP"

class OfferArgs(Args):
    offer_id: Identifier

class HistoryArgs(ProductArgs):
    limit: int = Field(default=10, ge=1, le=50, strict=True)

TOOL_INPUTS = {
    "get_organization_profile": NoArgs,
    "check_inventory": ProductArgs,
    "search_suppliers": SearchArgs,
    "get_supplier_offer": OfferArgs,
    "retrieve_purchase_history": HistoryArgs,
}

def _error(code: str, message: str, retryable: bool = False) -> ToolResult:
    return ToolResult(ok=False, error=ToolError(code=code, message=message, retryable=retryable))

class ProcurementTools:
    """A scoped tool registry with bounded read retries and structured errors.

    This class assumes AuthContext is trustworthy. Authentication and role
    enforcement, MCP exposure and irreversible writes belong to later phases.
    """
    def __init__(self, context: AuthContext, dsn: str | None = None, *, max_attempts: int = 2):
        if not 1 <= max_attempts <= 3:
            raise ValueError("max_attempts must be between 1 and 3")
        self.context = context
        self.dsn = dsn or os.getenv("DATABASE_URL")
        self.max_attempts = max_attempts

    def _query_once(self, sql: str, params: tuple[Any, ...]) -> list[dict]:
        kwargs = {"connect_timeout": 4, "row_factory": dict_row}
        if self.dsn:
            conn = psycopg.connect(self.dsn, **kwargs)
        else:
            conn = psycopg.connect(
                host="127.0.0.1", port=5433, dbname="procurement", user="procurement",
                password=os.getenv("PROCUREMENT_DB_PASSWORD", ""), **kwargs,
            )
        with conn:
            conn.execute("SET TRANSACTION READ ONLY  ")
            conn.execute("SET LOCAL statement_timeout = '3000ms'")
            return list(conn.execute(sql, params).fetchall())

    @staticmethod
    def tool_schemas() -> dict[str, dict]:
        """JSON Schemas for tool calling/MCP registration."""
        return {name: cls.model_json_schema() for name, cls in TOOL_INPUTS.items()}

    def execute(self, name: str, parameters: dict | None = None) -> ToolResult:
        schema = TOOL_INPUTS.get(name)
        if schema is None:
            return _error("FORBIDDEN", "Tool is not available in procurement planning.")
        try:
            args = schema.model_validate({} if parameters is None else parameters)
        except ValidationError:
            return _error("INVALID_ARGUMENT", "Tool arguments failed validation.")
        for attempt in range(self.max_attempts):
            try:
                return self._dispatch(name, args)
            except psycopg.errors.QueryCanceled:
                code, message = "TIMEOUT", "Database read timed out."
            except psycopg.OperationalError:
                code, message = "UNAVAILABLE", "Database connection unavailable."
            except psycopg.DatabaseError:
                return _error("UNAVAILABLE", "Database read failed.")
            if attempt + 1 < self.max_attempts:
                time.sleep(0.15 * (attempt + 1))
        return _error(code, message, retryable=True)

    def _dispatch(self, name: str, args: Args) -> ToolResult:
        org = self.context.organization_id
        if name == "get_organization_profile":
            rows = self._query_once("SELECT id, name, sector FROM organizations WHERE id=%s", (org,))
            return ToolResult(ok=True, data=rows[0]) if rows else _error("NOT_FOUND", "Organization not found.")
        if name == "check_inventory":
            rows = self._query_once(
                """SELECT p.id AS product_id, p.name AS product_name, i.id AS inventory_id,
                          COALESCE(i.quantity_available,0) AS quantity_available
                   FROM products p LEFT JOIN inventory i
                     ON i.organization_id=p.organization_id AND i.product_id=p.id
                   WHERE p.organization_id=%s AND p.id=%s""", (org, args.product_id)
            )
            return ToolResult(ok=True, data=rows[0]) if rows else _error("NOT_FOUND", "Product not found.")
        if name == "search_suppliers":
            rows = self._query_once(
                """SELECT o.id AS offer_id, o.supplier_id, s.name AS supplier_name,
                          o.product_id, o.quantity_available, o.unit_price_minor, o.currency,
                          o.delivery_date, o.version
                   FROM supplier_offers o JOIN suppliers s
                     ON s.organization_id=o.organization_id AND s.id=o.supplier_id
                   WHERE o.organization_id=%s AND o.product_id=%s AND o.delivery_date<=%s
                     AND o.currency=%s AND o.quantity_available>0 AND s.is_active
                   ORDER BY o.unit_price_minor, o.delivery_date, o.id LIMIT 100""",
                (org, args.product_id, args.deadline, args.currency),
            )
            return ToolResult(ok=True, data=rows)
        if name == "get_supplier_offer":
            rows = self._query_once(
                """SELECT o.id AS offer_id, o.supplier_id, s.name AS supplier_name,
                          o.product_id, o.quantity_available, o.unit_price_minor, o.currency,
                          o.delivery_date, o.version
                   FROM supplier_offers o JOIN suppliers s
                     ON s.organization_id=o.organization_id AND s.id=o.supplier_id
                   WHERE o.organization_id=%s AND o.id=%s AND s.is_active""", (org, args.offer_id)
            )
            return ToolResult(ok=True, data=rows[0]) if rows else _error("NOT_FOUND", "Offer not found.")
        if name == "retrieve_purchase_history":
            rows = self._query_once(
                """SELECT r.id AS request_id, r.product_id, r.quantity, r.deadline,
                          r.max_budget_minor, r.currency, r.created_at,
                          o.id AS order_id, o.total_minor AS executed_total_minor
                   FROM purchase_requests r LEFT JOIN purchase_orders o
                     ON o.organization_id=r.organization_id AND o.request_id=r.id
                   WHERE r.organization_id=%s AND r.user_id=%s AND r.product_id=%s
                   ORDER BY r.created_at DESC, r.id LIMIT %s""",
                (org, self.context.user_id, args.product_id, args.limit),
            )
            return ToolResult(ok=True, data=rows)
        return _error("FORBIDDEN", "Unknown tool.")
