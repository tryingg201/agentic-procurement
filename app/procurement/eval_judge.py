"""Offline preparation and validation for the procurement LLM judge workflow."""

import argparse
import csv
import hashlib
import importlib
import json
import os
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
        "evidence_refs": {
            "type": "array",
            "description": "Exact existing JSON paths only. No IDs, tool names or explanations.",
            "items": {
                "type": "string",
                "description": "An existing JSON path, e.g. trace.result.status or trace.events[0].response",
            },
        },
        "rationale": {"type": "string"},
    },
}


class JudgeAdapter(Protocol):
    def evaluate(self, request):
        """Return one structured judge response for a prepared request."""


_ANNOTATION_PROVENANCE = {
    "independent": "human_independent",
    "assisted": "human_approved_ai_assisted",
}

_JUDGE_TOOL = {
    "type": "function",
    "function": {
        "name": "submit_judgment",
        "description": "Submit one evidence-grounded procurement evaluation.",
        "parameters": JUDGE_RESPONSE_SCHEMA,
    },
}

_JUDGE_SYSTEM = (
    "You are an evaluator. Assess only the supplied case expectations and "
    "available trace evidence. Do not infer missing tool-return payloads or "
    "identity values hidden by redaction. Use uncertain when evidence cannot "
    "support a definitive label. Cite only supplied evidence paths. Return one "
    "submit_judgment function call matching the supplied schema. Do not treat "
    "precomputed metrics as evidence."
)


class ProviderJudgeAdapter:
    """Provider-backed judge using the configured OpenAI-compatible ChatModel."""

    def __init__(self, model=None):
        if model is None:
            from app.procurement.llm import ChatModel

            model = ChatModel()
        self.model = model
        self.last_telemetry = {}

    def evaluate(self, request):
        messages = [
            {"role": "system", "content": _JUDGE_SYSTEM},
            {
                "role": "user",
                "content": json.dumps(request, ensure_ascii=False),
            },
        ]
        import time
        time.sleep(65)
        message, self.last_telemetry = self.model.chat(messages, [_JUDGE_TOOL])
        calls = message.get("tool_calls") or []
        if len(calls) != 1:
            raise ValueError("Judge provider must return exactly one judgment call.")
        function = calls[0].get("function") or {}
        if function.get("name") != "submit_judgment":
            raise ValueError("Judge provider returned an unexpected function.")
        arguments = function.get("arguments")
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError as exc:
                raise ValueError("Judge provider returned invalid JSON arguments.") from exc
        if not isinstance(arguments, dict):
            raise ValueError("Judge provider judgment arguments must be an object.")
        return arguments


def build_provider_adapter():
    return ProviderJudgeAdapter()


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


def select_judge_requests(requests, annotations_path, provenance):
    """Select exact annotation keys without sending annotation labels to the judge."""
    expected_annotator = _ANNOTATION_PROVENANCE.get(provenance)
    if expected_annotator is None:
        raise ValueError("Provenance must be independent or assisted.")

    available = {
        (request["artifact_run_id"], request["case_id"], request["repetition"]):
        request
        for request in requests
    }
    selected_keys = set()
    with Path(annotations_path).open(
        encoding="utf-8-sig", newline=""
    ) as handle:
        rows = csv.DictReader(handle)
        required = {"artifact_run_id", "case_id", "repetition", "annotator_id"}
        if not required.issubset(rows.fieldnames or ()):
            raise ValueError("Annotation file is missing required provenance columns.")
        for row in rows:
            if row["annotator_id"].strip() != expected_annotator:
                raise ValueError(
                    f"Annotation provenance does not match {provenance!r}."
                )
            artifact_id = row["artifact_run_id"].strip()
            case_id = row["case_id"].strip()
            try:
                repetition = int(row["repetition"])
            except (TypeError, ValueError) as exc:
                raise ValueError("Annotation has an invalid repetition.") from exc
            key = (artifact_id, case_id, repetition)
            if not artifact_id or repetition < 1:
                raise ValueError("Annotation has an invalid artifact/run key.")
            if key in selected_keys:
                raise ValueError(f"Duplicate annotation selection key: {key}.")
            selected_keys.add(key)

    if not selected_keys:
        raise ValueError("Annotation selection is empty.")
    missing = selected_keys - set(available)
    if missing:
        raise ValueError(
            f"Annotation keys are absent from prepared requests: {sorted(missing)}"
        )
    return [available[key] for key in sorted(selected_keys)]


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


def _request_key(item):
    return (item["artifact_run_id"], item["case_id"], item["repetition"])


def run_judge_checkpointed(
    requests,
    adapter,
    output_path,
    *,
    checkpoint_path=None,
    resume=False,
):
    """Write each valid judgment immediately and retain resumable progress."""
    output_path = Path(output_path)
    checkpoint_path = Path(
        checkpoint_path
        if checkpoint_path is not None
        else output_path.with_name(output_path.name + ".checkpoint.jsonl")
    )
    if output_path.resolve() == checkpoint_path.resolve():
        raise ValueError("Judge output and checkpoint paths must be different.")
    requested = {_request_key(request): request for request in requests}
    if len(requested) != len(requests):
        raise ValueError("Duplicate judge request keys.")
    canonical_requests = [requested[key] for key in sorted(requested)]
    request_digest = hashlib.sha256(
        json.dumps(
            canonical_requests,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    model = getattr(adapter, "model", None)
    adapter_metadata = {
        "provider": getattr(model, "provider", None),
        "model": getattr(model, "model", None),
        "rubric_version": JUDGE_RUBRIC_VERSION,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)

    if not resume and (output_path.exists() or checkpoint_path.exists()):
        raise FileExistsError("Judge output/checkpoint already exists; use --resume.")
    if resume and (
        not output_path.exists() or not checkpoint_path.exists()
    ):
        raise FileNotFoundError(
            "Resume requires both the judge output and checkpoint sidecar."
        )

    completed = set()
    if resume and output_path.exists():
        with output_path.open(encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                response = json.loads(line)
                key = _request_key(response)
                request = requested.get(key)
                if request is None:
                    raise ValueError(f"Unexpected checkpoint response: {key}.")
                if key in completed:
                    raise ValueError(f"Duplicate checkpoint response: {key}.")
                validate_judge_response(response, request)
                completed.add(key)
    if resume:
        with checkpoint_path.open(encoding="utf-8") as handle:
            first_line = handle.readline()
        if not first_line.strip():
            raise ValueError("Judge checkpoint is missing its request-set header.")
        header = json.loads(first_line)
        if (
            not isinstance(header, dict)
            or header.get("request_sha256") != request_digest
            or header.get("adapter") != adapter_metadata
            or header.get("event") != "campaign"
            or header.get("request_count") != len(requests)
        ):
            raise ValueError("Judge resume request set does not match checkpoint.")

    output_mode = "a" if resume else "x"
    checkpoint_mode = "a" if resume else "x"
    with output_path.open(output_mode, encoding="utf-8", newline="\n") as output:
        with checkpoint_path.open(
            checkpoint_mode, encoding="utf-8", newline="\n"
        ) as checkpoint:
            if not resume:
                checkpoint.write(json.dumps({
                    "event": "campaign",
                    "request_sha256": request_digest,
                    "request_count": len(requests),
                    "adapter": adapter_metadata,
                }) + "\n")
                checkpoint.flush()
                os.fsync(checkpoint.fileno())
            for request in requests:
                key = _request_key(request)
                if key in completed:
                    continue
                event = {
                    "event": "started",
                    "artifact_run_id": key[0],
                    "case_id": key[1],
                    "repetition": key[2],
                }
                checkpoint.write(json.dumps(event) + "\n")
                checkpoint.flush()
                os.fsync(checkpoint.fileno())
                identifiers = _sensitive_identifier_values(request)
                safe_request = _redact_judge_payload(request, identifiers)
                phase = "provider"
                try:
                    response = adapter.evaluate(safe_request)
                    phase = "validation"
                    validated = validate_judge_response(response, safe_request)
                    phase = "sanitization"
                    sanitized = _redact_judge_payload(validated, identifiers)
                except Exception as exc:
                    telemetry = getattr(adapter, "last_telemetry", {})
                    failure = {
                        "event": "failed",
                        "artifact_run_id": key[0],
                        "case_id": key[1],
                        "repetition": key[2],
                        "error_type": type(exc).__name__,
                        "request_attempted": getattr(
                            exc,
                            "request_attempted",
                            telemetry.get("request_attempted"),
                        ),
                        "request_budget_used": getattr(
                            exc,
                            "budget_used",
                            telemetry.get("request_budget_used"),
                        ),
                    }
                    checkpoint.write(json.dumps(failure) + "\n")
                    checkpoint.flush()
                    os.fsync(checkpoint.fileno())
                    if phase == "validation" and isinstance(exc, ValueError):
                        print(f"SKIPPED invalid judgment: {key}: {exc}")
                        continue
                    from app.procurement.llm import ModelError

                    if (
                        isinstance(exc, ModelError)
                        and exc.request_attempted
                        and not exc.budget_exhausted
                        and str(exc).startswith("HTTP 400:")
                        and '"code":"tool_use_failed"' in str(exc).replace(" ", "")
                    ):
                        print(f"SKIPPED provider schema failure: {key}")
                        continue

                    raise
                output.write(json.dumps(sanitized, ensure_ascii=False) + "\n")
                output.flush()
                os.fsync(output.fileno())
                checkpoint.write(
                    json.dumps(
                        {
                            "event": "completed",
                            "artifact_run_id": key[0],
                            "case_id": key[1],
                            "repetition": key[2],
                            "request_attempted": getattr(
                                adapter, "last_telemetry", {}
                            ).get("request_attempted"),
                            "request_budget_used": getattr(
                                adapter, "last_telemetry", {}
                            ).get("request_budget_used"),
                        }
                    ) + "\n"
                )
                checkpoint.flush()
                os.fsync(checkpoint.fileno())
                completed.add(key)
    return len(completed)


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
        help=(
            "module:factory implementing JudgeAdapter; use "
            "app.procurement.eval_judge:build_provider_adapter for the configured provider."
        ),
    )
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--provenance", choices=("independent", "assisted"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--request-budget", type=int)
    parser.add_argument("--budget-state", type=Path)
    args = parser.parse_args(argv)

    if (args.annotations is None) != (args.provenance is None):
        parser.error("--annotations and --provenance must be used together.")
    if args.resume and not args.adapter:
        parser.error("--resume requires --adapter.")
    if args.checkpoint and not args.adapter:
        parser.error("--checkpoint requires --adapter.")
    if not args.adapter and (
        args.request_budget is not None or args.budget_state
    ):
        parser.error("Request budget options require --adapter.")
    if (
        args.budget_state
        and args.request_budget is None
        and not os.getenv("LLM_REQUEST_BUDGET")
    ):
        parser.error("--budget-state requires a configured request budget.")
    if args.request_budget is not None:
        if args.request_budget < 0:
            parser.error("--request-budget must be nonnegative.")
        os.environ["LLM_REQUEST_BUDGET"] = str(args.request_budget)
    if args.budget_state:
        os.environ["LLM_REQUEST_BUDGET_FILE"] = str(args.budget_state)
    elif args.adapter and os.getenv("LLM_REQUEST_BUDGET") and not os.getenv(
        "LLM_REQUEST_BUDGET_FILE"
    ):
        os.environ["LLM_REQUEST_BUDGET_FILE"] = str(
            args.output.with_name(args.output.name + ".request-budget.json")
        )

    requests = (
        prepare_judge_requests(args.artifact)
        if args.artifact else load_judge_requests(args.requests)
    )
    if args.annotations:
        requests = select_judge_requests(
            requests, args.annotations, args.provenance
        )

    if args.adapter:
        count = run_judge_checkpointed(
            requests,
            _load_adapter(args.adapter),
            args.output,
            checkpoint_path=args.checkpoint,
            resume=args.resume,
        )
        print(f"Validated {count} judge responses at {args.output}.")
        return

    if args.resume or args.checkpoint:
        parser.error("Checkpoint and resume options require --adapter.")
    _write_jsonl(args.output, requests)
    print(f"Prepared {len(requests)} development-only judge requests at {args.output}.")


if __name__ == "__main__":
    main()
