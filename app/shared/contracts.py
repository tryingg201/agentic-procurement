"""Shared bootstrap DTOs; no permission checks or order execution occur here."""
from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class DTO(BaseModel):
    model_config = ConfigDict(extra="forbid")

class PurchaseRequest(DTO):
    request_id: str
    organization_id: str
    user_id: str
    product_id: str
    quantity: int = Field(gt=0)
    deadline: date
    max_budget_minor: int = Field(ge=0)
    currency: str = Field(default="EGP", pattern=r"^[A-Z]{3}$")
    notes: str = ""

class Allocation(DTO):
    source: Literal["inventory", "supplier"]
    source_id: str
    offer_version: str | None = None
    quantity: int = Field(gt=0)
    unit_price_minor: int = Field(ge=0)
    delivery_date: date

class ProcurementPlan(DTO):
    request_id: str
    organization_id: str
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    allocations: list[Allocation] = Field(min_length=1)
    total_minor: int = Field(ge=0)
    evidence_ids: list[str] = Field(default_factory=list)
    rationale: str

class ComplianceDecision(DTO):
    decision: Literal["approve", "revise", "escalate"]
    reasons: list[str]
    policy_ids: list[str] = Field(default_factory=list)
    required_approval_roles: list[str] = Field(default_factory=list)

class ToolError(DTO):
    code: Literal["NOT_FOUND", "FORBIDDEN", "INVALID_ARGUMENT", "CONFLICT", "TIMEOUT", "UNAVAILABLE"]
    message: str
    retryable: bool = False

class ToolResult(DTO):
    ok: bool
    data: dict | list | None = None
    error: ToolError | None = None
