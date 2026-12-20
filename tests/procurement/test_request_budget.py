import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from app.procurement.llm import ChatModel, ModelError
from app.procurement.request_budget import (
    RequestBudget,
    RequestBudgetExceeded,
    configured_request_budget,
)


class RequestBudgetTests(unittest.TestCase):
    def test_persistent_budget_counts_failed_attempts_and_blocks_next_call(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary) / "budget.json"
            budget = RequestBudget(1, state)
            with patch.dict(
                "os.environ",
                {
                    "LLM_PROVIDER": "gemini",
                    "LLM_MODEL": "offline-test",
                    "GEMINI_API_KEY": "synthetic-offline-test",
                },
            ), patch(
                "app.procurement.llm.urlopen",
                side_effect=URLError("offline test"),
            ) as urlopen:
                model = ChatModel(request_budget=budget)
                with self.assertRaises(ModelError) as first:
                    model.chat([], [])
                self.assertTrue(first.exception.request_attempted)
                self.assertEqual(first.exception.budget_used, 1)
                with self.assertRaises(ModelError) as second:
                    model.chat([], [])
                self.assertTrue(second.exception.budget_exhausted)
                self.assertFalse(second.exception.request_attempted)
                self.assertEqual(second.exception.budget_used, 1)
                self.assertEqual(urlopen.call_count, 1)

            stored = json.loads(state.read_text(encoding="utf-8"))
            self.assertEqual(stored["attempted"], 1)
            resumed = RequestBudget(1, state)
            with self.assertRaises(RequestBudgetExceeded):
                resumed.reserve_attempt()

    def test_concurrent_reservations_cannot_exceed_persisted_limit(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary) / "budget.json"
            budgets = [RequestBudget(3, state) for _ in range(8)]

            def reserve(budget):
                try:
                    budget.reserve_attempt()
                    return True
                except RequestBudgetExceeded:
                    return False

            with ThreadPoolExecutor(max_workers=8) as executor:
                accepted = list(executor.map(reserve, budgets))

            self.assertEqual(sum(accepted), 3)
            self.assertEqual(json.loads(state.read_text())["attempted"], 3)

    def test_invalid_budget_values_are_rejected(self):
        for value in (-1, True, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                RequestBudget(value)

    def test_external_usage_can_seed_a_new_persistent_window(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary) / "budget.json"
            budget = RequestBudget(10, state, initial_attempts=7)
            self.assertEqual(budget.reserve_attempt(), 8)
            self.assertEqual(
                json.loads(state.read_text(encoding="utf-8"))["attempted"],
                8,
            )

    def test_environment_configures_persisted_budget_and_initial_usage(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary) / "environment-budget.json"
            with patch.dict(
                "os.environ",
                {
                    "LLM_REQUEST_BUDGET": "5",
                    "LLM_REQUEST_BUDGET_INITIAL_USED": "2",
                    "LLM_REQUEST_BUDGET_FILE": str(state),
                },
                clear=False,
            ):
                budget = configured_request_budget()
                self.assertEqual(budget.limit, 5)
                self.assertEqual(budget.reserve_attempt(), 3)

    def test_persisted_budget_cannot_be_raised_in_the_same_window(self):
        with tempfile.TemporaryDirectory() as temporary:
            state = Path(temporary) / "fixed-budget.json"
            RequestBudget(5, state).reserve_attempt()
            with self.assertRaisesRegex(ValueError, "Cannot increase"):
                RequestBudget(6, state)

    def test_budget_state_without_limit_is_rejected(self):
        with patch.dict(
            "os.environ",
            {"LLM_REQUEST_BUDGET_FILE": "unused-budget-state"},
            clear=True,
        ), self.assertRaisesRegex(ValueError, "requires LLM_REQUEST_BUDGET"):
            configured_request_budget()


if __name__ == "__main__":
    unittest.main()
