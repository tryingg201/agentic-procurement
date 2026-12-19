"""Deterministic tests for redaction and sanitized trace export."""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.procurement.export_failing_traces import export_failing_traces
from app.procurement.eval_runner import redact as redact_evaluation_record
from app.procurement.privacy import redact_sensitive


class PrivacyTests(unittest.TestCase):
    def test_redacts_free_text_and_sensitive_fields_without_mutation(self):
        source = {
            "message": (
                "Contact alex.smith@example.org at +1 (415) 555-2671"
            ),
            "user_id": "employee-184",
            "national_id": "12345678901234",
            "api_key": "test-secret-value",
            "result": {
                "plan": {
                    "total_minor": 24000,
                    "allocations": [{"quantity": 3}],
                },
                "case": "PROC-001 on 2026-12-19",
            },
        }
        original = copy.deepcopy(source)

        sanitized = redact_sensitive(
            source, secrets=("test-secret-value",)
        )

        self.assertEqual(source, original)
        self.assertNotIn("alex.smith@example.org", json.dumps(sanitized))
        self.assertNotIn("415", json.dumps(sanitized))
        self.assertNotIn("employee-184", json.dumps(sanitized))
        self.assertNotIn("12345678901234", json.dumps(sanitized))
        self.assertNotIn("test-secret-value", json.dumps(sanitized))
        self.assertEqual(sanitized["result"]["plan"]["total_minor"], 24000)
        self.assertEqual(
            sanitized["result"]["plan"]["allocations"][0]["quantity"], 3
        )
        self.assertEqual(
            sanitized["result"]["case"], "PROC-001 on 2026-12-19"
        )

    def test_evaluation_log_redactor_includes_environment_secrets(self):
        source = {
            "reason_detail": (
                "provider token test-provider-token; "
                "contact sam@example.org"
            ),
        }
        with patch.dict(
            os.environ, {"GEMINI_API_KEY": "test-provider-token"}
        ):
            sanitized = redact_evaluation_record(source)

        self.assertNotIn("test-provider-token", json.dumps(sanitized))
        self.assertNotIn("sam@example.org", json.dumps(sanitized))
        self.assertIn("test-provider-token", source["reason_detail"])

    def test_redacts_email_followed_by_sentence_punctuation(self):
        sanitized = redact_sensitive(
            {"message": "Contact buyer@example.test."}
        )
        self.assertEqual(sanitized["message"], "Contact [REDACTED].")

    def test_redacts_trace_export_and_preserves_source_artifact(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            artifact = root / "source"
            output = root / "evidence" / "failing_traces"
            artifact.mkdir()
            source_record = {
                "case_id": "PROC-001",
                "repetition": 1,
                "elapsed_ms": 100,
                "result": {
                    "status": "escalated",
                    "reason_code": "TEST_FAILURE",
                    "reason_detail": (
                        "alex.smith@example.org called +20 10 1234 5678"
                    ),
                    "tool_calls": [],
                    "request_id": "request-908",
                },
                "score": {
                    "strict_pass": False,
                    "task_success": False,
                },
                "events": [{"user_id": "employee-184"}],
            }
            source_path = artifact / "runs.jsonl"
            original_text = json.dumps(source_record) + "\n"
            source_path.write_text(original_text, encoding="utf-8")

            exported_path, count = export_failing_traces(
                artifact, output
            )
            exported_text = exported_path.read_text(encoding="utf-8")
            exported = json.loads(exported_text)

            self.assertEqual(count, 1)
            self.assertEqual(source_path.read_text(encoding="utf-8"),
                             original_text)
            self.assertNotIn("alex.smith@example.org", exported_text)
            self.assertNotIn("1234 5678", exported_text)
            self.assertNotIn("request-908", exported_text)
            self.assertNotIn("employee-184", exported_text)
            self.assertEqual(exported["score"]["strict_pass"], False)
            self.assertEqual(
                exported["result"]["reason_detail"],
                "[REDACTED] called [REDACTED]",
            )


if __name__ == "__main__":
    unittest.main()
