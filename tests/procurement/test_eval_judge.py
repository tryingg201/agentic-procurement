import json
import csv
import tempfile
import unittest
from pathlib import Path

from app.procurement.eval_judge import (
    JUDGE_RUBRIC_VERSION,
    ProviderJudgeAdapter,
    build_judge_request,
    load_judge_requests,
    prepare_judge_requests,
    run_judge,
    run_judge_checkpointed,
    select_judge_requests,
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

    def test_selects_independent_and_assisted_keys_separately(self):
        requests = [
            {
                "artifact_run_id": "dev-artifact",
                "case_id": f"PROC-{index:03}",
                "repetition": 1,
                "rubric_version": JUDGE_RUBRIC_VERSION,
                "rubric": {},
                "case": {},
                "trace": {},
            }
            for index in range(1, 21)
        ]
        with tempfile.TemporaryDirectory() as temporary:
            independent_path = Path(temporary) / "independent.csv"
            assisted_path = Path(temporary) / "assisted.csv"
            columns = [
                "artifact_run_id", "case_id", "repetition", "annotator_id",
                "correctness", "hallucination", "constraint_adherence",
                "task_success",
            ]
            for path, indexes, annotator in (
                (independent_path, range(1, 6), "human_independent"),
                (assisted_path, range(6, 21), "human_approved_ai_assisted"),
            ):
                with path.open("w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=columns)
                    writer.writeheader()
                    for index in indexes:
                        writer.writerow({
                            "artifact_run_id": "dev-artifact",
                            "case_id": f"PROC-{index:03}",
                            "repetition": 1,
                            "annotator_id": annotator,
                            "correctness": "hidden-label-not-copied",
                        })

            independent = select_judge_requests(
                requests,
                independent_path,
                "independent",
            )
            assisted = select_judge_requests(requests, assisted_path, "assisted")

        self.assertEqual(len(independent), 5)
        self.assertEqual(len(assisted), 15)
        self.assertTrue(all(int(item["case_id"][-3:]) <= 5 for item in independent))
        self.assertTrue(all(int(item["case_id"][-3:]) > 5 for item in assisted))
        self.assertNotIn("correctness", independent[0])

    def test_selection_rejects_mixed_provenance(self):
        request = {
            "artifact_run_id": "dev-artifact",
            "case_id": "PROC-001",
            "repetition": 1,
        }
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "labels.csv"
            path.write_text(
                "artifact_run_id,case_id,repetition,annotator_id\n"
                "dev-artifact,PROC-001,1,human_approved_ai_assisted\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "provenance"):
                select_judge_requests([request], path, "independent")

    def test_provider_adapter_uses_structured_tool_response(self):
        response = {
            "artifact_run_id": "dev-artifact",
            "case_id": "PROC-001",
            "repetition": 1,
            "correctness": "uncertain",
            "hallucination": "uncertain",
            "constraint_adherence": "uncertain",
            "task_success": "uncertain",
            "evidence_refs": ["trace.result"],
            "rationale": "Evidence was insufficient.",
        }

        class MockProvider:
            def chat(self, messages, tools):
                self.messages = messages
                self.tools = tools
                return {
                    "tool_calls": [{
                        "function": {
                            "name": "submit_judgment",
                            "arguments": json.dumps(response),
                        }
                    }]
                }, {"request_attempted": True}

        provider = MockProvider()
        adapter = ProviderJudgeAdapter(provider)
        self.assertEqual(
            adapter.evaluate({
                "artifact_run_id": "dev-artifact",
                "case_id": "PROC-001",
                "repetition": 1,
            }),
            response,
        )
        self.assertEqual(provider.tools[0]["function"]["name"], "submit_judgment")

    def test_checkpoint_resume_skips_completed_and_retries_failed_key(self):
        requests = [
            {"artifact_run_id": "dev-artifact", "case_id": f"PROC-00{i}",
             "repetition": 1}
            for i in (1, 2)
        ]
        calls = []

        class FailsOnce:
            def evaluate(self, request):
                calls.append(request["case_id"])
                if request["case_id"] == "PROC-002":
                    raise RuntimeError("offline simulated provider failure")
                return {
                    **request,
                    "correctness": "uncertain",
                    "hallucination": "uncertain",
                    "constraint_adherence": "uncertain",
                    "task_success": "uncertain",
                    "evidence_refs": ["trace.result"],
                    "rationale": "Not enough evidence.",
                }

        class ResumeAdapter:
            def evaluate(self, request):
                calls.append(request["case_id"])
                return {
                    **request,
                    "correctness": "uncertain",
                    "hallucination": "uncertain",
                    "constraint_adherence": "uncertain",
                    "task_success": "uncertain",
                    "evidence_refs": ["trace.result"],
                    "rationale": "Not enough evidence.",
                }

        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "judge.jsonl"
            with self.assertRaisesRegex(RuntimeError, "simulated"):
                run_judge_checkpointed(requests, FailsOnce(), output)
            completed = run_judge_checkpointed(
                requests, ResumeAdapter(), output, resume=True
            )
            responses = [
                json.loads(line)
                for line in output.read_text(encoding="utf-8").splitlines()
            ]
            events = [
                json.loads(line)
                for line in Path(str(output) + ".checkpoint.jsonl")
                .read_text(encoding="utf-8").splitlines()
            ]

        self.assertEqual(completed, 2)
        self.assertEqual(len(responses), 2)
        self.assertEqual(calls, ["PROC-001", "PROC-002", "PROC-002"])
        self.assertIn("failed", [item["event"] for item in events])

    def test_resume_rejects_changed_requests_or_provider_model(self):
        request = {
            "artifact_run_id": "dev-artifact",
            "case_id": "PROC-001",
            "repetition": 1,
            "trace": {"result": "original"},
        }

        class Adapter:
            def __init__(self, provider, model):
                self.model = type(
                    "Model", (), {"provider": provider, "model": model}
                )()

            def evaluate(self, item):
                return {
                    "artifact_run_id": item["artifact_run_id"],
                    "case_id": item["case_id"],
                    "repetition": item["repetition"],
                    "correctness": "uncertain",
                    "hallucination": "uncertain",
                    "constraint_adherence": "uncertain",
                    "task_success": "uncertain",
                    "evidence_refs": ["trace.result"],
                    "rationale": "Insufficient evidence.",
                }

        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "judge.jsonl"
            run_judge_checkpointed([request], Adapter("mock", "model-a"), output)
            changed_request = dict(request, trace={"result": "changed"})
            with self.assertRaisesRegex(ValueError, "does not match"):
                run_judge_checkpointed(
                    [changed_request],
                    Adapter("mock", "model-a"),
                    output,
                    resume=True,
                )
            with self.assertRaisesRegex(ValueError, "does not match"):
                run_judge_checkpointed(
                    [request],
                    Adapter("mock", "model-b"),
                    output,
                    resume=True,
                )

    def test_checkpoint_path_cannot_alias_judge_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "judge.jsonl"
            with self.assertRaisesRegex(ValueError, "must be different"):
                run_judge_checkpointed(
                    [{
                        "artifact_run_id": "dev-artifact",
                        "case_id": "PROC-001",
                        "repetition": 1,
                    }],
                    object(),
                    output,
                    checkpoint_path=output,
                )
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
