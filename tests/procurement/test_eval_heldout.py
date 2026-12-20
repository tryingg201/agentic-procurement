"""Offline tests for held-out selective retry handling."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.procurement import eval_heldout
from app.procurement.llm import ChatModel


def record(case_id, repetition, status="no_feasible_plan",
           reason_code="INSUFFICIENT_SUPPLY", strict_pass=True):
    return {
        "case_id": case_id,
        "repetition": repetition,
        "elapsed_ms": 10,
        "result": {
            "status": status,
            "reason_code": reason_code,
            "llm_calls": [],
        },
        "score": {
            "tool_true_positives": 1,
            "tool_expected": 1,
            "tool_actual_scored": 1,
            "task_success": strict_pass,
            "strict_pass": strict_pass,
            "parameter_correct": 1,
            "parameter_total": 1,
            "rationale_currency_check": {
                "status": "not_applicable",
            },
        },
    }


class HeldoutRetryTests(unittest.TestCase):
    def test_selects_only_model_unavailable_runs(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            runs = [
                record(
                    f"PROC-{(index - 1) // 5 + 1:03}",
                    (index - 1) % 5 + 1,
                    status=(
                        "escalated" if index <= 22
                        else "no_feasible_plan"
                    ),
                    reason_code=(
                        "MODEL_UNAVAILABLE" if index <= 22
                        else "INSUFFICIENT_SUPPLY"
                    ),
                )
                for index in range(1, 26)
            ]
            (folder / "runs.jsonl").write_text(
                "\n".join(json.dumps(run) for run in runs),
                encoding="utf-8",
            )

            selection = eval_heldout.load_retry_selection(folder)

            self.assertEqual(len(selection), 22)
            self.assertEqual(
                selection,
                {
                    (run["case_id"], run["repetition"])
                    for run in runs[:22]
                },
            )

    def test_rejects_duplicate_source_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            duplicate = record("PROC-001", 1)
            (folder / "runs.jsonl").write_text(
                "\n".join(
                    json.dumps(item)
                    for item in (duplicate, duplicate)
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(
                RuntimeError, "Duplicate run"
            ):
                eval_heldout.load_retry_selection(folder)

    def test_rejects_retry_metadata_mismatch(self):
        fields = {
            "provider": "gemini",
            "model": "model",
            "split": "held_out",
            "prompt_version": "procurement-v2",
            "prompt_sha256": "prompt",
            "dataset_sha256": "dataset",
            "baseline_db_sha256": "database",
            "llm_source_sha256": "source",
            "repetitions": 5,
            "database_port": 5434,
            "llm_delay_seconds": 6,
            "delay_seconds": 15,
        }
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "metadata.json").write_text(
                json.dumps({"run_id": "original", **fields}),
                encoding="utf-8",
            )
            current = dict(fields, run_id=None)
            current["prompt_sha256"] = "changed"

            with self.assertRaisesRegex(
                RuntimeError, "prompt_sha256"
            ):
                eval_heldout.validate_retry_metadata(
                    folder, current
                )

    def test_budget_guard_keeps_frozen_retry_source_metadata_compatible(self):
        source_hash = eval_heldout.digest(
            Path("app/procurement/llm.py").read_text(encoding="utf-8")
        )
        fields = {
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "split": "held_out",
            "prompt_version": "procurement-v2",
            "prompt_sha256": "prompt",
            "dataset_sha256": "dataset",
            "baseline_db_sha256": "database",
            "llm_source_sha256": eval_heldout.LEGACY_RETRY_LLM_SOURCE_SHA256,
            "repetitions": 5,
            "database_port": 5434,
            "llm_delay_seconds": 6,
            "delay_seconds": 15,
        }
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "metadata.json").write_text(
                json.dumps({"run_id": "frozen-original", **fields}),
                encoding="utf-8",
            )
            current = dict(
                fields,
                llm_source_sha256=(
                    eval_heldout.BUDGET_GUARDED_RETRY_LLM_SOURCE_SHA256
                ),
            )
            self.assertEqual(
                eval_heldout.validate_retry_metadata(folder, current),
                "frozen-original",
            )
            self.assertEqual(
                source_hash,
                "8afcfe4e9890ed7a511154150f49abe75bc00177347f037245c388af9566a7e9",
            )
            current["llm_source_sha256"] = source_hash
            with self.assertRaisesRegex(RuntimeError, "llm_source_sha256"):
                eval_heldout.validate_retry_metadata(folder, current)

            current["llm_source_sha256"] = "unrecognized-source"
            with self.assertRaisesRegex(RuntimeError, "llm_source_sha256"):
                eval_heldout.validate_retry_metadata(folder, current)

    def test_combines_only_selected_records_and_excludes_provider_errors(self):
        expected = [("A", 1), ("B", 1), ("C", 1)]
        original = [
            record("A", 1),
            record(
                "B", 1, status="escalated",
                reason_code="MODEL_UNAVAILABLE",
                strict_pass=False,
            ),
            record(
                "C", 1, status="escalated",
                reason_code="MODEL_UNAVAILABLE",
                strict_pass=False,
            ),
        ]
        retried = [
            record("B", 1),
            record(
                "C", 1, status="escalated",
                reason_code="MODEL_UNAVAILABLE",
                strict_pass=False,
            ),
        ]

        combined = eval_heldout.combine_retry_records(
            original, retried, {("B", 1), ("C", 1)}, expected
        )
        summary = eval_heldout.summarize_records(combined)

        self.assertEqual(combined[0], original[0])
        self.assertEqual(combined[1], retried[0])
        self.assertEqual(combined[2], retried[1])
        self.assertEqual(summary["record_count"], 3)
        self.assertEqual(summary["model_evaluation_count"], 2)
        self.assertEqual(summary["runs"], 2)
        self.assertEqual(summary["strict_pass_rate"], 1)
        self.assertEqual(
            summary["unresolved_provider_errors"],
            [{
                "case_id": "C",
                "repetition": 1,
                "reason_code": "MODEL_UNAVAILABLE",
            }],
        )

    def test_rejects_unexpected_retry_keys(self):
        with self.assertRaisesRegex(RuntimeError, "Unexpected retry"):
            eval_heldout.combine_retry_records(
                [record("A", 1)],
                [record("unexpected", 1)],
                {("A", 1)},
                [("A", 1)],
            )

    def test_dry_run_validates_and_creates_no_artifact_or_model_call(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "original"
            source.mkdir()
            fields = {
                "provider": "gemini",
                "model": "test-model",
                "split": "held_out",
                "prompt_version": "procurement-v2",
                "prompt_sha256": "digest",
                "dataset_sha256": "digest",
                "baseline_db_sha256": "db-hash",
                "llm_source_sha256": "digest",
                "repetitions": 5,
                "database_port": 5434,
                "llm_delay_seconds": 6,
                "delay_seconds": 15,
            }
            (source / "metadata.json").write_text(
                json.dumps({"run_id": "source-run", **fields}),
                encoding="utf-8",
            )
            original_runs = [
                record(
                    "CASE-1", index,
                    status=(
                        "escalated" if index == 1
                        else "no_feasible_plan"
                    ),
                    reason_code=(
                        "MODEL_UNAVAILABLE" if index == 1
                        else "INSUFFICIENT_SUPPLY"
                    ),
                )
                for index in range(1, 6)
            ]
            (source / "runs.jsonl").write_text(
                "\n".join(json.dumps(run) for run in original_runs),
                encoding="utf-8",
            )
            baseline_metadata = root / "baseline.json"
            baseline_metadata.write_text(
                json.dumps({
                    "provider": "gemini",
                    "model": "test-model",
                    "dataset_sha256": "digest",
                    "prompt_sha256": "digest",
                }),
                encoding="utf-8",
            )
            case = {"id": "CASE-1"}
            artifact_root = Path("artifacts/procurement")
            artifacts_before = set(
                artifact_root.glob("heldout-*")
            )

            with (
                patch("app.procurement.eval_heldout.snapshot",
                      return_value="db-hash"),
                patch("app.procurement.eval_heldout.BASELINE_METADATA",
                      baseline_metadata),
                patch("app.procurement.eval_heldout.digest",
                      return_value="digest"),
                patch("app.procurement.eval_heldout.revision",
                      return_value="revision"),
                patch("app.procurement.eval_heldout.load_heldout",
                      return_value=[case]),
                patch("app.procurement.eval_heldout.ChatModel",
                      return_value=SimpleNamespace(
                          provider="gemini", model="test-model"
                      )),
                patch("app.procurement.eval_heldout.evaluate_one") as evaluate,
                patch("app.procurement.eval_heldout.datetime") as clock,
            ):
                result = eval_heldout.run_final(
                    only_failed_from=source,
                    dry_run=True,
                )

            self.assertIsNone(result)
            evaluate.assert_not_called()
            self.assertEqual(
                set(artifact_root.glob("heldout-*")),
                artifacts_before,
            )
            clock.now.assert_not_called()

    def test_chat_model_initialization_does_not_open_network(self):
        environment = {
            "LLM_PROVIDER": "gemini",
            "LLM_MODEL": "test-model",
            "GEMINI_API_KEY": "test-only",
        }
        with patch.dict(os.environ, environment), patch(
            "app.procurement.llm.urlopen"
        ) as open_url:
            model = ChatModel()

        self.assertEqual(model.provider, "gemini")
        open_url.assert_not_called()


if __name__ == "__main__":
    unittest.main()
