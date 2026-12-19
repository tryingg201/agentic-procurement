import csv
import json
import unittest
from pathlib import Path

from app.procurement.eval_agreement import (
    LABEL_COLUMNS,
    compare_annotations,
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

    def test_expected_agreement_one_is_undefined(self):
        result = cohen_kappa(["yes", "yes"], ["yes", "yes"])
        self.assertEqual(result["observed_agreement"], 1.0)
        self.assertEqual(result["expected_agreement"], 1.0)
        self.assertIsNone(result["kappa"])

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

        source_runs = {
            (record["case_id"], record["repetition"]): record
            for line in (
                ROOT / "artifacts" / "procurement" / "20261219T141510872479Z"
                / "runs.jsonl"
            ).read_text(encoding="utf-8").splitlines()
            if line.strip()
            for record in [json.loads(line)]
        }
        for row in rows:
            record = source_runs[(row["case_id"], int(row["repetition"]))]
            self.assertNotEqual(
                record.get("result", {}).get("reason_code"), "MODEL_UNAVAILABLE"
            )


if __name__ == "__main__":
    unittest.main()
