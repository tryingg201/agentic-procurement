import copy
import json
import random
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from pydantic import ValidationError

from app.procurement.agent import ProcurementAgent, _verified_output
from app.shared.contracts import PurchaseRequest


ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "evals" / "procurement" / "cases.jsonl"


def load_case(case_id):
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        if line.strip():
            case = json.loads(line)
            if case["id"] == case_id:
                return case
    raise AssertionError(f"Missing test case {case_id}")


class ProcurementOfflineFuzzTests(unittest.TestCase):
    def test_malformed_and_missing_request_fields_are_rejected(self):
        request_data = copy.deepcopy(
            load_case("PROC-001")["initial_state"]["request"]
        )
        for value in (None, [], "not-an-object"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                PurchaseRequest.model_validate(value)

        required_fields = (
            "request_id",
            "organization_id",
            "user_id",
            "product_id",
            "quantity",
            "deadline",
            "max_budget_minor",
        )
        for field in required_fields:
            incomplete = dict(request_data)
            del incomplete[field]
            with self.subTest(field=field), self.assertRaises(ValidationError):
                PurchaseRequest.model_validate(incomplete)

        optional_fields_removed = dict(request_data)
        optional_fields_removed.pop("currency")
        optional_fields_removed.pop("notes")
        parsed = PurchaseRequest.model_validate(optional_fields_removed)
        self.assertEqual(parsed.currency, "EGP")
        self.assertEqual(parsed.notes, "")

        with self.assertRaises(ValidationError):
            PurchaseRequest.model_validate(
                dict(request_data, unexpected_field="reject-me")
            )

    def test_deterministic_invalid_quantity_fuzz(self):
        request_data = copy.deepcopy(
            load_case("PROC-001")["initial_state"]["request"]
        )
        rng = random.Random(20261219)
        invalid_quantities = [0, -1, None, "many", 1.5]
        invalid_quantities.extend(rng.randint(-1000, 0) for _ in range(32))
        for quantity in invalid_quantities:
            with self.subTest(quantity=quantity), self.assertRaises(ValidationError):
                PurchaseRequest.model_validate(
                    dict(request_data, quantity=quantity)
                )
        for currency in ("egp", "USDX", None):
            with self.subTest(currency=currency), self.assertRaises(ValidationError):
                PurchaseRequest.model_validate(
                    dict(request_data, currency=currency)
                )
        with self.assertRaises(ValidationError):
            PurchaseRequest.model_validate(
                dict(request_data, max_budget_minor=-1)
            )

    def test_expired_deadline_escalates_before_model_or_tool_use(self):
        case = load_case("PROC-001")
        request_data = dict(case["initial_state"]["request"], deadline="2026-12-17")
        request = PurchaseRequest.model_validate(request_data)
        model = Mock()
        tools = Mock()
        tools.context = SimpleNamespace(
            organization_id=request.organization_id,
            user_id=request.user_id,
        )

        result = ProcurementAgent(model, tools).run(
            request, case["conversation"], date(2026, 12, 18)
        )
        self.assertEqual(result.status, "escalated")
        self.assertEqual(result.reason_code, "DEADLINE_PASSED")
        model.chat.assert_not_called()
        tools.tool_schemas.assert_not_called()

    def test_unexpected_inventory_and_supplier_responses_fail_closed(self):
        case = load_case("PROC-001")
        request = PurchaseRequest.model_validate(case["initial_state"]["request"])
        as_of = date.fromisoformat(case["initial_state"]["as_of"])
        offer = {
            "offer_id": "lap-a",
            "quantity_available": 10,
            "unit_price_minor": 2400000,
            "delivery_date": "2026-12-20",
            "currency": "EGP",
            "version": "v1",
        }
        proposed = {
            "status": "plan_proposed",
            "plan": {
                "organization_id": request.organization_id,
                "request_id": request.request_id,
                "currency": request.currency,
                "allocations": [
                    {
                        "source": "inventory",
                        "source_id": "inv-laptop",
                        "quantity": 4,
                        "unit_price_minor": 0,
                        "offer_version": None,
                        "delivery_date": "2026-12-18",
                    },
                    {
                        "source": "supplier",
                        "source_id": "lap-a",
                        "quantity": 6,
                        "unit_price_minor": 2400000,
                        "offer_version": "v1",
                        "delivery_date": "2026-12-20",
                    },
                ],
                "total_minor": 14400000,
                "evidence_ids": ["laptop", "inv-laptop", "lap-a"],
                "rationale": "Use inventory before supplier stock.",
            },
        }
        base_evidence = {
            ("check_inventory", "laptop"): {
                "inventory_id": "inv-laptop",
                "quantity_available": 4,
            },
            ("search_suppliers", "laptop"): [offer],
            ("get_supplier_offer", "lap-a"): offer,
        }

        wrong_inventory = dict(base_evidence)
        wrong_inventory[("check_inventory", "laptop")] = {
            "inventory_id": "unexpected-inventory",
            "quantity_available": 4,
        }
        with self.assertRaisesRegex(ValueError, "Inventory allocation contradicts"):
            _verified_output(proposed, request, as_of, wrong_inventory)

        unconfirmed_offer = dict(base_evidence)
        del unconfirmed_offer[("get_supplier_offer", "lap-a")]
        with self.assertRaisesRegex(ValueError, "not confirmed or changed"):
            _verified_output(proposed, request, as_of, unconfirmed_offer)

        malformed_inventory = dict(base_evidence)
        malformed_inventory[("check_inventory", "laptop")] = {
            "inventory_id": "inv-laptop",
            "quantity_available": "unavailable",
        }
        with self.assertRaises((TypeError, ValueError, KeyError)):
            _verified_output(proposed, request, as_of, malformed_inventory)

    def test_plan_conflicting_with_budget_is_rejected(self):
        case = load_case("PROC-004")
        request = PurchaseRequest.model_validate(case["initial_state"]["request"])
        offer = {
            "offer_id": "server-offer",
            "quantity_available": 3,
            "unit_price_minor": 12000000,
            "delivery_date": "2026-12-20",
            "currency": "EGP",
            "version": "v1",
        }
        proposed = {
            "status": "plan_proposed",
            "plan": {
                "organization_id": request.organization_id,
                "request_id": request.request_id,
                "currency": request.currency,
                "allocations": [
                    {
                        "source": "supplier",
                        "source_id": "server-offer",
                        "quantity": 3,
                        "unit_price_minor": 12000000,
                        "offer_version": "v1",
                        "delivery_date": "2026-12-20",
                    },
                ],
                "total_minor": 36000000,
                "evidence_ids": ["server", "server-offer"],
                "rationale": "The plan exceeds the request budget.",
            },
        }
        evidence = {
            ("check_inventory", "server"): {
                "inventory_id": "inv-server",
                "quantity_available": 0,
            },
            ("search_suppliers", "server"): [offer],
            ("get_supplier_offer", "server-offer"): offer,
        }
        with self.assertRaisesRegex(ValueError, "No feasible plan"):
            _verified_output(
                proposed,
                request,
                date.fromisoformat(case["initial_state"]["as_of"]),
                evidence,
            )


if __name__ == "__main__":
    unittest.main()
