import hashlib
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from app.procurement.agent import (
    PROMPT_VERSION,
    PROMPTS,
    SYSTEM,
    SYSTEM_V2,
    SYSTEM_V3,
    ProcurementAgent,
)
from app.procurement.eval_heldout import validate_retry_metadata
from app.shared.contracts import PurchaseRequest


ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "evals" / "procurement" / "cases.jsonl"

FROZEN_PROMPT_HASHES = {
    "procurement-v1": "af82745bc2cd9f37767a5283ce8374afee103b81ef7d00bfef7a37b5be60518e",
    "procurement-v2": "c64cd8ef21e9ea29f9f7869aba1faa0d64f46e4c4320541d3dcf88513ea81361",
}


def load_development_case(case_id):
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        if line.strip():
            case = json.loads(line)
            if case["id"] == case_id and case["split"] == "development":
                return case
    raise AssertionError(f"Missing development case {case_id}")


class PromptVersionTests(unittest.TestCase):
    def test_v1_and_v2_prompt_hashes_remain_frozen(self):
        self.assertEqual(PROMPTS["procurement-v1"], SYSTEM)
        self.assertEqual(PROMPTS["procurement-v2"], SYSTEM_V2)
        for version, expected_hash in FROZEN_PROMPT_HASHES.items():
            actual_hash = hashlib.sha256(
                PROMPTS[version].encode("utf-8")
            ).hexdigest()
            self.assertEqual(actual_hash, expected_hash)

    def test_v3_is_additive_and_default_remains_v1(self):
        self.assertEqual(PROMPT_VERSION, "procurement-v1")
        self.assertEqual(SYSTEM_V3[:len(SYSTEM_V2)], SYSTEM_V2)
        self.assertEqual(PROMPTS["procurement-v3"], SYSTEM_V3)
        self.assertIn("Example 1", SYSTEM_V3)
        self.assertIn("Example 2", SYSTEM_V3)
        self.assertNotIn("PROC-", SYSTEM_V3)

    def test_agent_explicitly_selects_v3_without_live_model(self):
        case = load_development_case("PROC-001")
        request = PurchaseRequest.model_validate(
            case["initial_state"]["request"]
        )

        class FakeModel:
            def __init__(self):
                self.messages = None

            def chat(self, messages, tools):
                self.messages = messages
                return {"content": "{}", "tool_calls": []}, {"usage": {}}

        class FakeTools:
            def __init__(self):
                self.context = SimpleNamespace(
                    organization_id=request.organization_id,
                    user_id=request.user_id,
                )

            def tool_schemas(self):
                return {}

        model = FakeModel()
        tools = FakeTools()
        agent = ProcurementAgent(
            model, tools, prompt_version="procurement-v3", max_steps=1
        )
        result = agent.run(
            request,
            case["conversation"],
            date.fromisoformat(case["initial_state"]["as_of"]),
        )

        self.assertEqual(model.messages[0]["content"], SYSTEM_V3)
        self.assertEqual(result.prompt_version, "procurement-v3")
        self.assertEqual(
            ProcurementAgent(FakeModel(), tools).prompt_version,
            "procurement-v1",
        )

    def test_heldout_retry_metadata_remains_pinned_to_v2(self):
        fields = {
            "provider": "gemini",
            "model": "gemini-3.1-flash-lite",
            "split": "held_out",
            "prompt_version": "procurement-v2",
            "prompt_sha256": FROZEN_PROMPT_HASHES["procurement-v2"],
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
            retry = dict(fields, prompt_version="procurement-v3")
            with self.assertRaisesRegex(
                RuntimeError, "Retry metadata mismatch: prompt_version"
            ):
                validate_retry_metadata(folder, retry)


if __name__ == "__main__":
    unittest.main()
