"""M2 integration tests against the local M1 DB and mocked transient faults."""
import unittest
from unittest.mock import patch

import psycopg
from app.procurement.tools import AuthContext, ProcurementTools


class ProcurementToolTests(unittest.TestCase):
    def setUp(self):
        self.bank = ProcurementTools(AuthContext(organization_id="bank-demo", user_id="bank-employee"))
        self.tech = ProcurementTools(AuthContext(organization_id="tech-demo", user_id="tech-employee"))

    def test_profile(self):
        result = self.bank.execute("get_organization_profile")
        self.assertTrue(result.ok)
        self.assertEqual(result.data["sector"], "banking")

    def test_inventory_scope(self):
        self.assertEqual(self.bank.execute("check_inventory", {"product_id": "laptop"}).data["quantity_available"], 0)
        self.assertEqual(self.tech.execute("check_inventory", {"product_id": "laptop"}).data["quantity_available"], 4)
        self.assertEqual(self.bank.execute("check_inventory", {"product_id": "monitor"}).error.code, "NOT_FOUND")

    def test_supplier_filters(self):
        result = self.bank.execute("search_suppliers", {"product_id": "laptop", "deadline": "2026-12-23", "currency": "EGP"})
        self.assertTrue(result.ok)
        self.assertEqual([offer["offer_id"] for offer in result.data], ["lap-b", "lap-c"])
        self.assertEqual(sum(offer["quantity_available"] for offer in result.data), 20)

    def test_offer_scope(self):
        self.assertEqual(self.bank.execute("get_supplier_offer", {"offer_id": "lap-a"}).data["unit_price_minor"], 2800000)
        self.assertEqual(self.tech.execute("get_supplier_offer", {"offer_id": "lap-a"}).data["unit_price_minor"], 2400000)
        self.assertEqual(self.bank.execute("get_supplier_offer", {"offer_id": "lap-inactive"}).error.code, "NOT_FOUND")

    def test_history_is_per_user(self):
        result = self.tech.execute("retrieve_purchase_history", {"product_id": "laptop"})
        self.assertTrue(result.ok)
        self.assertEqual([row["request_id"] for row in result.data], ["req-stock"])
        other = ProcurementTools(AuthContext(organization_id="tech-demo", user_id="other-user"))
        self.assertEqual(other.execute("retrieve_purchase_history", {"product_id": "laptop"}).data, [])

    def test_rejects_identity_override_and_unknown_tool(self):
        self.assertEqual(self.bank.execute("check_inventory", {"product_id": "laptop", "organization_id": "tech-demo"}).error.code, "INVALID_ARGUMENT")
        self.assertEqual(self.bank.execute("create_purchase_order", {}).error.code, "FORBIDDEN")

    def test_invalid_deadline(self):
        self.assertEqual(self.bank.execute("search_suppliers", {"product_id": "laptop", "deadline": "not-a-date"}).error.code, "INVALID_ARGUMENT")

    def test_transient_retry(self):
        with patch.object(self.bank, "_query_once", side_effect=[psycopg.OperationalError("down"), [{"id": "bank-demo"}]]) as query:
            result = self.bank.execute("get_organization_profile")
        self.assertTrue(result.ok)
        self.assertEqual(query.call_count, 2)

    def test_retry_exhaustion(self):
        with patch.object(self.bank, "_query_once", side_effect=psycopg.OperationalError("down")) as query:
            result = self.bank.execute("get_organization_profile")
        self.assertFalse(result.ok)
        self.assertEqual(result.error.code, "UNAVAILABLE")
        self.assertTrue(result.error.retryable)
        self.assertEqual(query.call_count, 2)

    def test_timeout_structured_error(self):
        with patch.object(self.bank, "_query_once", side_effect=psycopg.errors.QueryCanceled("timeout")):
            result = self.bank.execute("get_organization_profile")
        self.assertEqual(result.error.code, "TIMEOUT")


if __name__ == "__main__":
    unittest.main()
