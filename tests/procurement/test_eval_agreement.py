import csv
import json
import unittest
from pathlib import Path

from app.procurement.eval_agreement import (
    LABEL_COLUMNS,
    compare_annotations,
    compare_judge_provenance,
    cohen_kappa,
    load_development_case_ids,
)


ROOT = Path(__file__).resolve().parents[2]


class CohenKappaTests(unittest.TestCase):
    def test_perfect_agreement_with_multiple_categories(self):
        result = cohen_kappa(
            ["correct", "incorrect", "uncertain"],
            ["correct", "incorrect", "uncertain"],
        )
        self.assertEqual(result["n"], 3)
        self.assertEqual(result["kappa"], 1.0)

    def test_complete_disagreement(self):
        result = cohen_kappa(["yes", "no"], ["no", "yes"])
        self.assertEqual(result["kappa"], -1.0)

    def test_missing_labels_are_excluded_pairwise(self):
        result = cohen_kappa(["yes", "", "no"], ["yes", "no", "no"])
        self.assertEqual(result["n"], 2)
        self.assertEqual(result["excluded_pairs"], 1)
        self.assertEqual(result["kappa"], 1.0)

    def test_no_pairs_is_undefined(self):
        result = cohen_kappa([None, " "], ["yes", None])
        self.assertEqual(result["n"], 0)
        self.assertIsNone(result["observed_agreement"])
        self.assertIsNone(result["kappa"])
        self.assertEqual(result["kappa_reason"], "no_paired_labels")

    def test_expected_agreement_one_is_undefined(self):
        result = cohen_kappa(["yes", "yes"], ["yes", "yes"])
        self.assertEqual(result["observed_agreement"], 1.0)
        self.assertEqual(result["expected_agreement"], 1.0)
        self.assertIsNone(result["kappa"])
        self.assertEqual(result["kappa_reason"], "expected_agreement_is_one")

    def test_judge_agreement_is_separated_by_annotation_provenance(self):
        independent = [
            {
                "artifact_run_id": "dev",
                "case_id": f"PROC-00{i}",
                "repetition": "1",
                "annotator_id": "human_independent",
                "correctness": label,
            }
            for i, label in ((1, "correct"), (2, "incorrect"))
        ]
        assisted = [{
            "artifact_run_id": "dev",
            "case_id": "PROC-003",
            "repetition": "1",
            "annotator_id": "human_approved_ai_assisted",
            "correctness": "correct",
        }]
        judge_independent = [
            {
                "artifact_run_id": "dev",
                "case_id": f"PROC-00{i}",
                "repetition": 1,
                "correctness": label,
            }
            for i, label in ((1, "correct"), (2, "correct"))
        ]
        judge_assisted = [{
            "artifact_run_id": "dev",
            "case_id": "PROC-003",
            "repetition": 1,
            "correctness": "incorrect",
        }]

        independent_result = compare_judge_provenance(
            independent, judge_independent, "independent",
            {"PROC-001", "PROC-002", "PROC-003"},
        )
        assisted_result = compare_judge_provenance(
            assisted, judge_assisted, "assisted",
            {"PROC-001", "PROC-002", "PROC-003"},
        )

        self.assertEqual(
            independent_result["dimensions"]["correctness"]["n"], 2
        )
        self.assertEqual(
            assisted_result["dimensions"]["correctness"]["n"], 1
        )
        self.assertEqual(assisted_result["provenance"], "assisted")
        self.assertIn("not independent", assisted_result["ground_truth_note"])

    def test_length_mismatch_is_rejected(self):
        with self.assertRaises(ValueError):
            cohen_kappa(["yes"], ["yes", "no"])

    def test_csv_rows_are_paired_by_development_run_key(self):
        rows = [
            {
                "artifact_run_id": "dev-run",
                "case_id": "PROC-001",
                "repetition": "1",
                "annotator_id": "human",
                "correctness": "correct",
            },
            {
                "artifact_run_id": "dev-run",
                "case_id": "PROC-001",
                "repetition": "1",
                "annotator_id": "judge",
                "correctness": "correct",
            },
        ]
        result = compare_annotations(
            rows, "human", "judge", {"PROC-001"}
        )
        self.assertEqual(result["dimensions"]["correctness"]["n"], 1)
        self.assertIsNone(result["dimensions"]["correctness"]["kappa"])

    def test_heldout_and_duplicate_rows_are_rejected(self):
        row = {
            "artifact_run_id": "dev-run",
            "case_id": "PROC-005",
            "repetition": "1",
            "annotator_id": "human",
        }
        with self.assertRaisesRegex(ValueError, "development split"):
            compare_annotations([row], "human", "judge", {"PROC-001"})

        duplicate = dict(row, case_id="PROC-001")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            compare_annotations(
                [duplicate, duplicate], "human", "judge", {"PROC-001"}
            )

    def test_annotation_template_is_blank_and_development_only(self):
        template_path = (
            ROOT / "evals" / "procurement" / "human_annotation_template.csv"
        )
        with template_path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        development_ids = load_development_case_ids(
            ROOT / "evals" / "procurement" / "cases.jsonl"
        )
        self.assertEqual({row["case_id"] for row in rows}, development_ids)
        self.assertEqual(len(rows), 20)
        for row in rows:
            for column in ("annotator_id", *LABEL_COLUMNS, "evidence_refs", "rationale"):
                self.assertEqual(row[column], "")

        synthetic_runs_path = (
            ROOT / "tests" / "procurement" / "fixtures"
            / "annotation_run_selection.jsonl"
        )
        with synthetic_runs_path.open(encoding="utf-8") as handle:
            synthetic_runs = [
                json.loads(line) for line in handle if line.strip()
            ]
        synthetic_keys = {
            (record["case_id"], record["repetition"])
            for record in synthetic_runs
        }
        self.assertEqual(len(synthetic_keys), len(synthetic_runs))
        self.assertEqual(
            {case_id for case_id, _ in synthetic_keys},
            development_ids,
        )

        first_valid_repetition = {}
        for record in sorted(
            synthetic_runs,
            key=lambda item: (item["case_id"], item["repetition"]),
        ):
            if record.get("result", {}).get("reason_code") != "MODEL_UNAVAILABLE":
                first_valid_repetition.setdefault(
                    record["case_id"], record["repetition"]
                )

        template_keys = {
            (row["case_id"], int(row["repetition"])) for row in rows
        }
        self.assertEqual(len(template_keys), len(rows))
        self.assertEqual(
            template_keys,
            set(first_valid_repetition.items()),
        )


if __name__ == "__main__":
    unittest.main()
