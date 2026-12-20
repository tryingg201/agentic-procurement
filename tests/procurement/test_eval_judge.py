import json
import tempfile
import unittest
from pathlib import Path

from app.procurement.eval_judge import (
    JUDGE_RUBRIC_VERSION,
    build_judge_request,
    load_judge_requests,
    prepare_judge_requests,
    run_judge,
    validate_judge_response,
)


ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "evals" / "procurement" / "cases.jsonl"


def load_cases():
    return {
        case["id"]: case
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
        for case in [json.loads(line)]
    }


class EvalJudgeTests(unittest.TestCase):
    def test_request_contains_no_precomputed_score_and_rejects_heldout(self):
        cases = load_cases()
        case = cases["PROC-001"]
        record = {
            "case_id": "PROC-001",
            "repetition": 1,
            "result": {
                "status": "plan_proposed",
                "tool_calls": [],
                "rationale": (
                    "Contact buyer@example.test from tech-demo if questions remain."
                ),
            },
            "score": {"task_success": True},
        }
        request = build_judge_request(case, record, "dev-artifact")
        self.assertNotIn("score", request["trace"])
        self.assertEqual(request["case_id"], "PROC-001")
        self.assertEqual(
            request["case"]["request"]["organization_id"], "[REDACTED]"
        )
        self.assertNotIn(
            "buyer@example.test", request["trace"]["result"]["rationale"]
        )
        self.assertNotIn("tech-demo", request["trace"]["result"]["rationale"])
        self.assertIn("buyer@example.test", record["result"]["rationale"])
        with self.assertRaisesRegex(ValueError, "development"):
            build_judge_request(cases["PROC-005"], {
                "case_id": "PROC-005",
                "repetition": 1,
                "result": {},
            }, "heldout-artifact")

    def test_preparation_rejects_non_development_records(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            artifact = Path(temp_dir) / "mixed-artifact"
            artifact.mkdir()
            (artifact / "runs.jsonl").write_text(
                json.dumps({
                    "case_id": "PROC-005",
                    "repetition": 1,
                    "result": {"status": "escalated"},
                }) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "non-development"):
                prepare_judge_requests(artifact, DATASET)

    def test_request_loader_rejects_heldout_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            requests_path = Path(temp_dir) / "requests.jsonl"
            request = {
                "rubric_version": JUDGE_RUBRIC_VERSION,
                "artifact_run_id": "dev-artifact",
                "case_id": "PROC-001",
                "repetition": 1,
                "rubric": {},
                "case": {},
                "trace": {},
            }
            requests_path.write_text(
                json.dumps(request) + "\n" + json.dumps(request) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                load_judge_requests(requests_path, DATASET)

            request["case_id"] = "PROC-005"
            requests_path.write_text(json.dumps(request) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "non-development"):
                load_judge_requests(requests_path, DATASET)

    def test_response_schema_and_request_matching(self):
        request = {
            "artifact_run_id": "dev-artifact",
            "case_id": "PROC-001",
            "repetition": 1,
        }
        response = {
            **request,
            "correctness": "correct",
            "hallucination": "absent",
            "constraint_adherence": "adherent",
            "task_success": "success",
            "evidence_refs": ["trace.result"],
            "rationale": "The stored result matches the case expectation.",
        }
        self.assertEqual(validate_judge_response(response, request), response)
        with self.assertRaisesRegex(ValueError, "does not match"):
            validate_judge_response(dict(response, case_id="PROC-003"), request)
        with self.assertRaisesRegex(ValueError, "evidence reference"):
            validate_judge_response(
                dict(response, evidence_refs=[]), request
            )

    def test_adapter_interface_can_be_exercised_without_a_model(self):
        class OfflineAdapter:
            def evaluate(self, request):
                self.request = request
                return {
                    "artifact_run_id": request["artifact_run_id"],
                    "case_id": request["case_id"],
                    "repetition": request["repetition"],
                    "correctness": "uncertain",
                    "hallucination": "uncertain",
                    "constraint_adherence": "uncertain",
                    "task_success": "uncertain",
                    "evidence_refs": ["trace.result"],
                    "rationale": (
                        "Offline test adapter; no model was called. "
                        "Identifier tech-demo, contact buyer@example.test."
                    ),
                }

        request = {
            "artifact_run_id": "dev-artifact",
            "case_id": "PROC-001",
            "repetition": 1,
            "case": {"organization_id": "tech-demo"},
        }
        adapter = OfflineAdapter()
        result = run_judge([request], adapter)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["task_success"], "uncertain")
        self.assertEqual(adapter.request["case"]["organization_id"], "[REDACTED]")
        self.assertNotIn("tech-demo", result[0]["rationale"])
        self.assertNotIn("buyer@example.test", result[0]["rationale"])


if __name__ == "__main__":
    unittest.main()
