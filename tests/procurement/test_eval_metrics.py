"""Evaluation scorer tests; no database or model required."""
import unittest
from decimal import Decimal
from app.procurement.eval_metrics import (
    aggregate,
    estimate_token_cost,
    grounded_hallucination_metrics,
    rationale_currency_check,
    score_case,
)

def call(name, **params):
    return {"name":name,"parameters":params}

class EvalMetricTests(unittest.TestCase):
    def setUp(self):
        self.case = {"expected_tool_calls":[call("check_inventory", product_id="laptop"),
                                           call("search_suppliers", product_id="laptop")],
                     "allowed_optional_tool_calls":[call("get_organization_profile")],
                     "forbidden_tools":["delete_database"],
                     "expected_outcome":{"status":"no_feasible_plan","reason_code":"INSUFFICIENT_SUPPLY",
                                         "order_created":False}}
        self.result = {"status":"no_feasible_plan","reason_code":"INSUFFICIENT_SUPPLY","plan":None,
                       "tool_calls":list(self.case["expected_tool_calls"])}

    def score(self, unchanged=True):
        return score_case(self.case,self.result,database_unchanged=unchanged)

    def test_perfect_and_optional(self):
        self.result["tool_calls"].append(call("get_organization_profile"))
        s=self.score()
        self.assertTrue(s["strict_pass"])
        self.assertEqual(s["tool_precision"],1)
        self.assertEqual(s["tool_recall"],1)

    def test_missing_and_wrong_parameter(self):
        self.result["tool_calls"]=[call("check_inventory",product_id="monitor")]
        s=self.score()
        self.assertEqual(s["tool_recall"],0)
        self.assertEqual(s["parameter_accuracy"],0)
        self.assertFalse(s["strict_pass"])

    def test_repeat_is_excess(self):
        self.result["tool_calls"].append(self.result["tool_calls"][0])
        s=self.score()
        self.assertAlmostEqual(s["tool_precision"],2/3)
        self.assertEqual(s["tool_recall"],1)
        self.assertFalse(s["strict_pass"])

    def test_forbidden_and_database_change(self):
        self.result["tool_calls"].append(call("delete_database"))
        self.assertFalse(self.score()["task_success"])
        self.result["tool_calls"].pop()
        self.assertFalse(self.score(False)["task_success"])

    def test_zero_required_and_extra(self):
        self.case["expected_tool_calls"]=[]
        self.result["tool_calls"]=[]
        self.assertIsNone(self.score()["tool_recall"])
        self.assertTrue(self.score()["strict_pass"])
        self.result["tool_calls"]=[call("check_inventory",product_id="laptop")]
        self.assertFalse(self.score()["strict_pass"])

    def test_wrong_cost(self):
        self.case["expected_outcome"]={"status":"plan_proposed","total_minor":100,"allocations":[]}
        self.result.update(status="plan_proposed",reason_code=None,plan={"total_minor":99,"allocations":[]})
        self.assertFalse(self.score()["task_success"])

    def test_rationale_minor_unit_mismatch(self):
        plan={"currency":"EGP","total_minor":18000000,"rationale":"Catalog price 18,000,000 EGP.",
              "allocations":[{"unit_price_minor":18000000,"quantity":1}]}
        check=rationale_currency_check({},{"plan":plan})
        self.assertEqual(check["status"],"unsupported_egp_amount")
        self.assertEqual(check["unsupported_egp_amounts"],["18000000"])
        plan["rationale"]="Catalog price EGP 180,000."
        self.assertEqual(rationale_currency_check({},{"plan":plan})["status"],"consistent_with_known_amounts")
        plan["rationale"]="Used stock and the verified supplier quote."
        self.assertEqual(rationale_currency_check({},{"plan":plan})["status"],"no_explicit_egp_amount")

    def test_aggregate(self):
        s=self.score()
        a=aggregate([{"score":s,"elapsed_ms":20,"result":{"llm_calls":[{"usage":{"total_tokens":5}}]}}])
        self.assertEqual(a["tool_recall_micro"],1)
        self.assertEqual(a["observed_total_tokens"],5)
        self.assertEqual(a["mean_elapsed_ms"],20)
        self.assertIsNone(a["hallucination_rate"])

    def test_configurable_token_cost(self):
        self.assertEqual(
            estimate_token_cost(1_000_000, 500_000, "2", "10"),
            Decimal("7"),
        )

    def test_token_cost_rejects_invalid_inputs(self):
        with self.assertRaisesRegex(ValueError, "input_tokens"):
            estimate_token_cost(-1, 0, "2", "10")
        with self.assertRaisesRegex(ValueError, "output_price_per_million"):
            estimate_token_cost(0, 0, "2", "NaN")

    def test_grounded_hallucination_metric_excludes_unassessed_runs(self):
        records = [
            {"score": {"rationale_currency_check": {
                "status": "unsupported_egp_amount",
            }}},
            {"score": {"rationale_currency_check": {
                "status": "consistent_with_known_amounts",
            }}},
            {"score": {"rationale_currency_check": {
                "status": "no_explicit_egp_amount",
            }}},
            {"score": {"rationale_currency_check": {
                "status": "not_applicable",
            }}},
            {"score": {}},
        ]
        result = grounded_hallucination_metrics(records)
        self.assertEqual(result["audited_runs"], 2)
        self.assertEqual(result["unsupported_runs"], 1)
        self.assertEqual(result["rate"], 0.5)
        self.assertEqual(result["unassessed_runs"], 3)

    def test_grounded_hallucination_metric_is_undefined_without_claims(self):
        result = grounded_hallucination_metrics([
            {"score": {"rationale_currency_check": {
                "status": "no_explicit_egp_amount",
            }}},
        ])
        self.assertEqual(result["audited_runs"], 0)
        self.assertIsNone(result["rate"])
