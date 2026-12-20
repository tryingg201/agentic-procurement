import os
import pytest
from app.shared.contracts import ProcurementPlan, PurchaseRequest

def pytest_collection_modifyitems(config, items):
    if os.getenv("DATABASE_URL"):
        return
    skip = pytest.mark.skip(reason="DATABASE_URL not set")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)

def pytest_configure(config):
    config.addinivalue_line("markers", "db: needs the seeded Postgres database")

@pytest.fixture
def tech_req():
    return PurchaseRequest(request_id="t-req", organization_id="tech-demo", user_id="tech-employee", product_id="laptop",
                           quantity=10, deadline="2026-12-23", max_budget_minor=18000000)

@pytest.fixture
def tech_plan():
    return ProcurementPlan(request_id="t-req", organization_id="tech-demo", currency="EGP", total_minor=14400000, rationale="ok",
                           allocations=[dict(source="inventory", source_id="inv-laptop", quantity=4, unit_price_minor=0, delivery_date="2026-12-18"),
                                        dict(source="supplier", source_id="lap-a", offer_version="v1", quantity=6, unit_price_minor=2400000,
                                             delivery_date="2026-12-20")])
