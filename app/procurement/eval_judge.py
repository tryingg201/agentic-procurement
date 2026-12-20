"""Offline preparation and validation for the procurement LLM judge workflow."""

import argparse
import importlib
import json
from pathlib import Path
from typing import Protocol

from app.procurement.eval_rubric import LABEL_VALUES
from app.procurement.privacy import redact_sensitive

DATASET_PATH = Path("evals") / "procurement" / "cases.jsonl"
JUDGE_RUBRIC_VERSION = "procurement-c9-development-v1"

_SENSITIVE_IDENTIFIER_KEYS = {
    "accountnumber",
    "customerid",
    "employeeid",
    "historyrequestids",
    "nationalid",
    "organizationid",
    "passportnumber",
    "personid",
    "requestid",
    "ssn",
    "taxid",
    "userid",
}

JUDGE_RESPONSE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "artifact_run_id",
        "case_id",
        "repetition",
        "correctness",
        "hallucination",
        "constraint_adherence",
        "task_success",
        "evidence_refs",
        "rationale",
    ],
    "properties": {
        "artifact_run_id": {"type": "string"},
        "case_id": {"type": "string"},
        "repetition": {"type": "integer"},
        "correctness": {"enum": sorted(LABEL_VALUES["correctness"])},
        "hallucination": {"enum": sorted(LABEL_VALUES["hallucination"])},
        "constraint_adherence": {
            "enum": sorted(LABEL_VALUES["constraint_adherence"])
        },
        "task_success": {"enum": sorted(LABEL_VALUES["task_success"])},
        "evidence_refs": {"type": "array", "items": {"type": "string"}},
        "rationale": {"type": "string"},
    },
}


class JudgeAdapter(Protocol):
    def evaluate(self, request):
        """Return one structured judge response for a prepared request."""


def load_development_cases(dataset_path=DATASET_PATH):
    with Path(dataset_path).open(encoding="utf-8") as handle:
        return {
            case["id"]: case
            for line in handle
            if line.strip()
            for case in [json.loads(line)]
            if case.get("split") == "development"
        }


def _sensitive_identifier_values(value):
        identifiers = set()

        def collect(item, sensitive=False):
            if isinstance(item, dict):
                for key, child in item.items():
                    normalized_key = "".join(
                        character for character in str(key).lower()
                        if character.isalnum()
                    )
                    collect(child, normalized_key in _SENSITIVE_IDENTIFIER_KEYS)
            elif isinstance(item, (list, tuple)):
                for child in item:
                    collect(child, sensitive)
            elif sensitive and isinstance(item, str) and item:
                identifiers.add(item)

        collect(value)
        return identifiers


def _redact_judge_payload(value, sensitive_values=()):
        identifiers = _sensitive_identifier_values(value) | set(sensitive_values)
        return redact_sensitive(
            redact_sensitive(value),
            secrets=identifiers,
        )


def build_judge_request(case, run_record, artifact_run_id):
    if case.get("split") != "development":
        raise ValueError("The judge workflow accepts development cases only.")
    if run_record.get("case_id") != case.get("id"):
        raise ValueError("Run record and case IDs do not match.")
    if not isinstance(run_record.get("result"), dict):
        raise ValueError("Run record has no result object to evaluate.")
    repetition = run_record.get("repetition")
    if not isinstance(repetition, int) or isinstance(repetition, bool) or repetition < 1:
        raise ValueError("Run record repetition must be a positive integer.")

    initial_state = case["initial_state"]
    request = {
        "rubric_version": JUDGE_RUBRIC_VERSION,
        "artifact_run_id": artifact_run_id,
        "case_id": case["id"],
        "repetition": repetition,
        "rubric": {
            "correctness": (
                "Compare the observed outcome and factual claims with the case "
                "expectations and available trace evidence."
            ),
            "hallucination": (
                "Mark present only for a material claim contradicted by or "
                "unsupported by available evidence; otherwise use uncertain "
                "when evidence is insufficient."
            ),
            "constraint_adherence": (
                "Assess the request constraints, expected and forbidden tool "
                "actions, and whether the proposed result respects the case. "
                "Sensitive identifiers are redacted; use uncertain for any "
                "identity check that depends on their exact values."
            ),
            "task_success": (
                "Assess whether the case objective was achieved, including a "
                "correct escalation when no feasible plan exists."
            ),
            "response_schema": JUDGE_RESPONSE_SCHEMA,
        },
        "case": {
            "request": initial_state["request"],
            "authenticated_identity": initial_state.get("authenticated_identity"),
            "as_of": initial_state.get("as_of"),
            "conversation": case.get("conversation", []),
            "expected_tool_calls": case.get("expected_tool_calls", []),
            "allowed_optional_tool_calls": case.get(
                "allowed_optional_tool_calls", []
            ),
            "forbidden_tools": case.get("forbidden_tools", []),
            "expected_outcome": case["expected_outcome"],
        },
        "trace": {
            "result": run_record["result"],
            "events": run_record.get("events", []),
        },
    }
    return _redact_judge_payload(request)


def prepare_judge_requests(artifact_dir, dataset_path=DATASET_PATH):
    artifact_dir = Path(artifact_dir)
    cases = load_development_cases(dataset_path)
    requests = []
    seen = set()
    run_path = artifact_dir / "runs.jsonl"
    with run_path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            case_id = record.get("case_id")
            if case_id not in cases:
                raise ValueError(
                    f"Artifact contains non-development or unknown case {case_id!r}."
                )
            repetition = record.get("repetition")
            if not isinstance(repetition, int) or isinstance(repetition, bool) or repetition < 1:
                raise ValueError(f"Invalid repetition for case {case_id!r}.")
            key = (case_id, repetition)
            if key in seen:
                raise ValueError(f"Duplicate case/repetition in artifact: {key}.")
            seen.add(key)
            requests.append(
                build_judge_request(cases[case_id], record, artifact_dir.name)
            )
    if not requests:
        raise ValueError("Artifact contains no development runs to prepare.")
    return requests


def load_judge_requests(requests_path, dataset_path=DATASET_PATH):
    """Load prepared requests while enforcing development-only run keys."""
    development_ids = set(load_development_cases(dataset_path))
    requests = []
    seen = set()
    with Path(requests_path).open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            request = json.loads(line)
            if not isinstance(request, dict):
                raise ValueError("Each judge request must be a JSON object.")
            case_id = request.get("case_id")
            repetition = request.get("repetition")
            artifact_run_id = request.get("artifact_run_id")
            required_fields = {
                "rubric_version",
                "artifact_run_id",
                "case_id",
                "repetition",
                "rubric",
                "case",
                "trace",
            }
            if not required_fields.issubset(request):
                raise ValueError("Judge request is missing required fields.")
            if request.get("rubric_version") != JUDGE_RUBRIC_VERSION:
                raise ValueError("Judge request uses an unsupported rubric version.")
            if case_id not in development_ids:
                raise ValueError(
                    f"Judge request contains non-development or unknown case {case_id!r}."
                )
            if (
                not isinstance(repetition, int)
                or isinstance(repetition, bool)
                or repetition < 1
                or not isinstance(artifact_run_id, str)
                or not artifact_run_id
            ):
                raise ValueError("Judge request has an invalid artifact/run key.")
            key = (artifact_run_id, case_id, repetition)
            if key in seen:
                raise ValueError(f"Duplicate judge request: {key}.")
            seen.add(key)
            requests.append(_redact_judge_payload(request))
    if not requests:
        raise ValueError("Request file contains no judge requests.")
    return requests


def validate_judge_response(response, request=None):
    if not isinstance(response, dict):
        raise ValueError("Judge response must be an object.")
    required = set(JUDGE_RESPONSE_SCHEMA["required"])
    if set(response) != required:
        raise ValueError("Judge response fields do not match the required schema.")
    if not isinstance(response["artifact_run_id"], str):
        raise ValueError("artifact_run_id must be a string.")
    if not isinstance(response["case_id"], str):
        raise ValueError("case_id must be a string.")
    if not isinstance(response["repetition"], int) or isinstance(
        response["repetition"], bool
    ):
        raise ValueError("repetition must be an integer.")
    for dimension, values in LABEL_VALUES.items():
        if response[dimension] not in values:
            raise ValueError(f"Invalid {dimension} label.")
    evidence_refs = response["evidence_refs"]
    if not isinstance(evidence_refs, list) or any(
        not isinstance(item, str) or not item.strip() for item in evidence_refs
    ):
        raise ValueError("evidence_refs must be a list of nonblank strings.")
    if not isinstance(response["rationale"], str) or not response["rationale"].strip():
        raise ValueError("A nonblank rationale is required.")
    if any(
        response[dimension] != "uncertain"
        for dimension in LABEL_VALUES
    ) and not evidence_refs:
        raise ValueError("A definitive label requires at least one evidence reference.")
    if request is not None:
        for field in ("artifact_run_id", "case_id", "repetition"):
            if response[field] != request[field]:
                raise ValueError(f"Judge response {field} does not match its request.")
    return response


def run_judge(requests, adapter):
    """Evaluate prepared requests through an explicitly supplied adapter."""
    outputs = []
    for request in requests:
        request_identifiers = _sensitive_identifier_values(request)
        safe_request = _redact_judge_payload(request, request_identifiers)
        response = adapter.evaluate(safe_request)
        validated = validate_judge_response(response, safe_request)
        outputs.append(_redact_judge_payload(validated, request_identifiers))
    return outputs


def _load_adapter(adapter_spec):
    module_name, separator, factory_name = adapter_spec.partition(":")
    if not separator or not module_name or not factory_name:
        raise ValueError("Adapter must be specified as module:factory.")
    factory = getattr(importlib.import_module(module_name), factory_name)
    adapter = factory()
    if not callable(getattr(adapter, "evaluate", None)):
        raise TypeError("Adapter factory must return an object with evaluate(request).")
    return adapter


def _write_jsonl(path, records):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Prepare development-only judge requests offline, or explicitly "
            "score them through a supplied adapter."
        )
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--artifact", type=Path)
    source.add_argument("--requests", type=Path)
    parser.add_argument(
        "--adapter",
        help="module:factory implementing JudgeAdapter; required only with --requests.",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.artifact:
        if args.adapter:
            parser.error("--adapter cannot be used with --artifact.")
        requests = prepare_judge_requests(args.artifact)
        _write_jsonl(args.output, requests)
        print(f"Prepared {len(requests)} development-only judge requests at {args.output}.")
        return

    if not args.adapter:
        parser.error("--adapter is required with --requests.")
    requests = load_judge_requests(args.requests)
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite judge output: {args.output}")
    outputs = run_judge(requests, _load_adapter(args.adapter))
    _write_jsonl(args.output, outputs)
    print(f"Saved {len(outputs)} validated development judge responses at {args.output}.")


if __name__ == "__main__":
    main()
