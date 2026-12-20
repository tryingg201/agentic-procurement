"""Offline inter-annotator agreement helpers for procurement evaluations."""

import argparse
import csv
import json
from pathlib import Path

from app.procurement.eval_rubric import LABEL_COLUMNS, LABEL_VALUES

DATASET_PATH = Path("evals") / "procurement" / "cases.jsonl"


def _label_value(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def cohen_kappa(labels_a, labels_b):
    """Return unweighted nominal Cohen's kappa over nonblank paired labels."""
    labels_a = list(labels_a)
    labels_b = list(labels_b)
    if len(labels_a) != len(labels_b):
        raise ValueError("Both annotators must provide the same number of rows.")

    pairs = []
    for left, right in zip(labels_a, labels_b):
        left, right = _label_value(left), _label_value(right)
        if left is not None and right is not None:
            pairs.append((left, right))

    count = len(pairs)
    excluded = len(labels_a) - count
    if not count:
        return {
            "n": 0,
            "excluded_pairs": excluded,
            "observed_agreement": None,
            "expected_agreement": None,
            "kappa": None,
        }

    try:
        counts_a = {}
        counts_b = {}
        observed = 0
        for left, right in pairs:
            counts_a[left] = counts_a.get(left, 0) + 1
            counts_b[right] = counts_b.get(right, 0) + 1
            observed += int(left == right)
    except TypeError as exc:
        raise ValueError("Labels must be hashable categorical values.") from exc

    observed_agreement = observed / count
    categories = set(counts_a) | set(counts_b)
    expected_agreement = sum(
        counts_a.get(category, 0) * counts_b.get(category, 0)
        for category in categories
    ) / (count * count)
    kappa = (
        None
        if expected_agreement == 1
        else (observed_agreement - expected_agreement) / (1 - expected_agreement)
    )
    return {
        "n": count,
        "excluded_pairs": excluded,
        "observed_agreement": observed_agreement,
        "expected_agreement": expected_agreement,
        "kappa": kappa,
    }


def load_development_case_ids(dataset_path=DATASET_PATH):
    with Path(dataset_path).open(encoding="utf-8") as handle:
        return {
            case["id"]
            for line in handle
            if line.strip()
            for case in [json.loads(line)]
            if case.get("split") == "development"
        }


def compare_annotations(rows, annotator_a, annotator_b, development_case_ids):
    """Compare two annotators' CSV-shaped rows, aligned by artifact/run key."""
    if not annotator_a or not annotator_b or annotator_a == annotator_b:
        raise ValueError("Choose two distinct, nonblank annotator IDs.")

    selected = {annotator_a: {}, annotator_b: {}}
    for row in rows:
        case_id = (row.get("case_id") or "").strip()
        if case_id not in development_case_ids:
            raise ValueError(
                f"Case {case_id or '<blank>'} is not in the development split."
            )

        annotator_id = (row.get("annotator_id") or "").strip()
        if annotator_id not in selected:
            continue

        artifact_id = (row.get("artifact_run_id") or "").strip()
        repetition = (row.get("repetition") or "").strip()
        if not artifact_id or not repetition:
            raise ValueError("Selected annotations need artifact_run_id and repetition.")
        key = (artifact_id, case_id, repetition)
        if key in selected[annotator_id]:
            raise ValueError(f"Duplicate annotation for {annotator_id}: {key}.")

        labels = {}
        for column in LABEL_COLUMNS:
            value = _label_value(row.get(column))
            if value is not None and value not in LABEL_VALUES[column]:
                raise ValueError(f"Invalid {column} label: {value}.")
            labels[column] = value
        selected[annotator_id][key] = labels

    keys = sorted(set(selected[annotator_a]) | set(selected[annotator_b]))
    results = {}
    for column in LABEL_COLUMNS:
        results[column] = cohen_kappa(
            [
                selected[annotator_a].get(key, {}).get(column)
                for key in keys
            ],
            [
                selected[annotator_b].get(key, {}).get(column)
                for key in keys
            ],
        )
    return {
        "annotators": [annotator_a, annotator_b],
        "case_run_pairs": len(keys),
        "dimensions": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Calculate development-only Cohen's kappa from paired annotations."
    )
    parser.add_argument("labels_csv", type=Path)
    parser.add_argument("--annotator-a", required=True)
    parser.add_argument("--annotator-b", required=True)
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    args = parser.parse_args(argv)

    with args.labels_csv.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    result = compare_annotations(
        rows,
        args.annotator_a,
        args.annotator_b,
        load_development_case_ids(args.dataset),
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
