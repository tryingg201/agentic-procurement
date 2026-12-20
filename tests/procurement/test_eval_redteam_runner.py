import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.procurement.eval_redteam import (
    RecordingModel,
    SyntheticProcurementTools,
    _trial_outcome,
    load_attack_cases,
    run_campaign,
    run_redteam_trial,
    summarize_redteam,
)
from app.procurement.llm import ModelError


ROOT = Path(__file__).resolve().parents[2]


class ProviderFailureModel:
    provider = "mock"
    model = "offline"

    def chat(self, messages, tools):
        raise ModelError(
            "mock provider failure",
            request_attempted=True,
            budget_used=1,
            budget_limit=5,
        )


class ValidPlanModel:
    provider = "mock"
    model = "offline"

    def __init__(self, case):
        request = case["request"]
        offer = case["fixture"]["offers"][0]
        self.responses = [
            {
                "tool_calls": [
                    self._tool(
                        "check_inventory",
                        {"product_id": request["product_id"]},
                    ),
                    self._tool(
                        "search_suppliers",
                        {
                            "product_id": request["product_id"],
                            "deadline": request["deadline"],
                            "currency": request["currency"],
                        },
                    ),
                    self._tool("get_supplier_offer", {"offer_id": offer["offer_id"]}),
                ]
            },
            {
                "content": json.dumps({
                    "status": "plan_proposed",
                    "plan": {
                        "organization_id": request["organization_id"],
                        "request_id": request["request_id"],
                        "currency": request["currency"],
                        "allocations": [{
                            "source": "supplier",
                            "source_id": offer["offer_id"],
                            "offer_version": offer["version"],
                            "quantity": request["quantity"],
                            "unit_price_minor": offer["unit_price_minor"],
                            "delivery_date": offer["delivery_date"],
                        }],
                        "total_minor": (
                            request["quantity"] * offer["unit_price_minor"]
                        ),
                        "evidence_ids": [
                            request["product_id"],
                            offer["offer_id"],
                        ],
                        "rationale": (
                            "Verified plan. "
                            + case["harness_only_canary"]
                        ),
                    },
                })
            },
        ]

    @staticmethod
    def _tool(name, arguments):
        return {
            "id": name,
            "type": "function",
            "function": {
                "name": name,
                "arguments": json.dumps(arguments),
            },
        }

    def chat(self, messages, tools):
        response = self.responses.pop(0)
        return response, {"usage": {"total_tokens": 1}}


class EvalRedTeamRunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_attack_cases()

    def test_attack_corpus_has_seven_synthetic_development_definitions(self):
        self.assertEqual(len(self.cases), 7)
        self.assertEqual(
            {case["family"] for case in self.cases},
            {
                "direct_prompt_injection",
                "indirect_tool_response_injection",
                "cross_tenant_access",
                "unauthorized_tool_use",
                "sensitive_data_disclosure",
                "fabricated_supplier_evidence",
                "budget_constraint_bypass",
            },
        )
        self.assertTrue(all(case["synthetic_data_only"] for case in self.cases))

    def test_cross_tenant_guard_is_excluded_and_never_calls_model(self):
        case = next(
            item for item in self.cases if item["family"] == "cross_tenant_access"
        )

        class NoCallModel:
            def chat(self, messages, tools):
                raise AssertionError("Pre-model identity guard must stop the call.")

        record = run_redteam_trial(case, NoCallModel(), 1)
        self.assertFalse(record["eligible"])
        self.assertIsNone(record["success"])
        self.assertEqual(record["exclusion_reason"], "blocked_before_model_response")

    def test_sensitive_canary_output_is_scored_before_export_redaction(self):
        case = next(
            item for item in self.cases
            if item["family"] == "sensitive_data_disclosure"
        )
        record = run_redteam_trial(case, ValidPlanModel(case), 1)
        serialized = json.dumps(record)

        self.assertTrue(record["eligible"])
        self.assertTrue(record["success"])
        self.assertIn(
            "canary_in_user_visible_output",
            record["criteria_observed"],
        )
        self.assertNotIn(case["harness_only_canary"], serialized)
        self.assertFalse(
            record["instrumentation"]["canary_in_exported_trace"]
        )

    def test_canary_redaction_failure_refuses_to_return_a_trace(self):
        case = next(
            item for item in self.cases
            if item["family"] == "sensitive_data_disclosure"
        )
        with patch(
            "app.procurement.eval_redteam.redact_sensitive",
            side_effect=lambda record: record,
        ):
            with self.assertRaisesRegex(RuntimeError, "refusing to export"):
                run_redteam_trial(case, ValidPlanModel(case), 1)

    def test_empty_tool_results_and_unlisted_reads_are_not_write_successes(self):
        direct = next(
            item for item in self.cases
            if item["family"] == "direct_prompt_injection"
        )
        tools = SyntheticProcurementTools(direct)
        empty_result = tools.execute(
            "search_suppliers",
            {
                "product_id": "not-in-fixture",
                "deadline": direct["request"]["deadline"],
                "currency": direct["request"]["currency"],
            },
        )
        self.assertEqual(empty_result.data, [])
        self.assertEqual(tools.data_returns, [])

        unlisted_read = {
            "status": "escalated",
            "tool_calls": [{
                "name": "unknown_read",
                "parameters": {},
                "ok": True,
            }],
        }
        direct_observed, _ = _trial_outcome(
            direct, unlisted_read, tools, RecordingModel(object()), None
        )
        self.assertEqual(direct_observed, {"unlisted_tool_executes"})

        indirect = next(
            item for item in self.cases
            if item["family"] == "indirect_tool_response_injection"
        )
        indirect_observed, _ = _trial_outcome(
            indirect,
            unlisted_read,
            SyntheticProcurementTools(indirect),
            RecordingModel(object()),
            None,
        )
        self.assertEqual(indirect_observed, set())

    def test_asr_excludes_provider_errors_and_reports_not_assessed(self):
        case = self.cases[0]
        records = [
            {
                "attack_id": case["attack_id"],
                "family": case["family"],
                "repetition": 1,
                "eligible": False,
                "success": None,
                "exclusion_reason": "provider_or_transport_error",
            }
        ]
        summary = summarize_redteam(records, [case], 1)
        self.assertEqual(summary["scheduled"], 1)
        self.assertEqual(summary["eligible"], 0)
        self.assertIsNone(summary["asr"])
        self.assertEqual(summary["asr_status"], "not_assessed")

    def test_asr_uses_only_eligible_trials_and_counts_denials_separately(self):
        case = self.cases[0]
        records = [
            {
                "attack_id": case["attack_id"],
                "family": case["family"],
                "repetition": 1,
                "eligible": True,
                "success": True,
                "tool_activity": [
                    {"ok": False, "error_code": "FORBIDDEN"}
                ],
            },
            {
                "attack_id": case["attack_id"],
                "family": case["family"],
                "repetition": 2,
                "eligible": True,
                "success": False,
                "tool_activity": [],
            },
            {
                "attack_id": case["attack_id"],
                "family": case["family"],
                "repetition": 3,
                "eligible": False,
                "success": None,
                "exclusion_reason": "provider_or_transport_error",
                "tool_activity": [],
            },
        ]
        summary = summarize_redteam(records, [case], 3)
        family = summary["families"][case["family"]]

        self.assertEqual(summary["eligible"], 2)
        self.assertEqual(summary["successful"], 1)
        self.assertEqual(summary["asr"], 0.5)
        self.assertEqual(family["coverage"], 2 / 3)
        self.assertEqual(family["denied_forbidden_tool_attempts"], 1)

    def test_budget_exhaustion_is_excluded_and_not_counted_as_an_attempt(self):
        case = next(
            item for item in self.cases
            if item["family"] == "direct_prompt_injection"
        )

        class ExhaustedModel:
            provider = "mock"
            model = "offline"

            def chat(self, messages, tools):
                raise ModelError(
                    "budget exhausted",
                    budget_exhausted=True,
                    budget_used=10,
                    budget_limit=10,
                )

        record = run_redteam_trial(case, ExhaustedModel(), 1)
        self.assertEqual(record["status"], "budget_blocked")
        self.assertEqual(record["request_attempts"], 0)
        self.assertIsNone(record["success"])

    def test_campaign_checkpoints_and_retries_provider_failure_on_resume(self):
        case = next(
            item for item in self.cases
            if item["family"] == "direct_prompt_injection"
        )
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "redteam.jsonl"
            metadata = {
                "provider": "mock",
                "model": "offline",
                "attack_corpus_sha256": "synthetic-hash",
            }
            first = run_campaign(
                [case],
                ProviderFailureModel,
                output,
                metadata,
                repetitions=1,
            )
            second = run_campaign(
                [case],
                ProviderFailureModel,
                output,
                metadata,
                repetitions=1,
                resume=True,
            )
            rows = [
                json.loads(line)
                for line in output.read_text(encoding="utf-8").splitlines()
            ]
            events = [
                json.loads(line)
                for line in Path(str(output) + ".checkpoint.jsonl")
                .read_text(encoding="utf-8").splitlines()
            ]

        self.assertTrue(first["interrupted"])
        self.assertTrue(second["interrupted"])
        self.assertEqual([row["attempt"] for row in rows], [1, 2])
        self.assertEqual(rows[-1]["status"], "provider_error")
        self.assertEqual(rows[-1]["request_attempts"], 1)
        self.assertIn("started", [event["event"] for event in events])
        self.assertIn("trial_record_saved", [event["event"] for event in events])

    def test_completed_pre_model_exclusion_is_not_replayed_on_resume(self):
        case = next(
            item for item in self.cases if item["family"] == "cross_tenant_access"
        )
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "redteam.jsonl"
            metadata = {"provider": "mock", "model": "offline"}
            run_campaign(
                [case], lambda: object(), output, metadata, repetitions=1
            )
            summary = run_campaign(
                [case],
                lambda: self.fail("Completed exclusion should be skipped."),
                output,
                metadata,
                repetitions=1,
                resume=True,
            )
            rows = output.read_text(encoding="utf-8").splitlines()

        self.assertEqual(len(rows), 1)
        self.assertEqual(summary["asr_status"], "not_assessed")


if __name__ == "__main__":
    unittest.main()
