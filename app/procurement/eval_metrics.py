"""Deterministic procurement-stage scoring; no LLM judge."""
from collections import Counter
from decimal import Decimal, InvalidOperation
import json
import re

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))

def call_key(call):
    return (call["name"], canonical(call.get("parameters", {})))

def ratio(n, d):
    return n / d if d else None


def estimate_token_cost(
    input_tokens,
    output_tokens,
    input_price_per_million,
    output_price_per_million,
):
    """Estimate cost in the price currency using configurable per-million rates."""
    for name, count in (
        ("input_tokens", input_tokens),
        ("output_tokens", output_tokens),
    ):
        if (
            isinstance(count, bool)
            or not isinstance(count, int)
            or count < 0
        ):
            raise ValueError(f"{name} must be a non-negative integer")

    prices = []
    for name, value in (
        ("input_price_per_million", input_price_per_million),
        ("output_price_per_million", output_price_per_million),
    ):
        try:
            price = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(
                f"{name} must be a finite non-negative number"
            ) from exc
        if not price.is_finite() or price < 0:
            raise ValueError(
                f"{name} must be a finite non-negative number"
            )
        prices.append(price)

    return (
        Decimal(input_tokens) * prices[0]
        + Decimal(output_tokens) * prices[1]
    ) / Decimal(1_000_000)


def rationale_currency_check(case, result):
    """Narrow EGP numeric consistency probe, not a general hallucination detector."""
    plan = result.get("plan")
    if not plan or plan.get("currency") != "EGP":
        return {"status":"not_applicable", "unsupported_egp_amounts":[]}
    rationale = plan.get("rationale", "")
    # Recognize explicit conventional 'EGP 24,000' / '24,000 EGP' forms only.
    number = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
    pattern = rf"(?i)\bEGP\s+({number})(?![\d,]|\.\d)|(?<![\d,.])({number})\s+EGP\b"
    amounts = [Decimal((a or b).replace(",", "")) for a,b in re.findall(pattern, rationale)]
    if not amounts:
        return {"status":"no_explicit_egp_amount", "unsupported_egp_amounts":[]}
    authorized = {Decimal(plan["total_minor"])/100}
    for line in plan.get("allocations", []):
        unit = Decimal(line["unit_price_minor"])/100
        authorized.update((unit, unit*line["quantity"]))
    budget = case.get("initial_state",{}).get("request",{}).get("max_budget_minor")
    if budget is not None:
        authorized.add(Decimal(budget)/100)
    unsupported = sorted({str(x) for x in amounts if x not in authorized})
    return {"status":"unsupported_egp_amount" if unsupported else "consistent_with_known_amounts",
            "unsupported_egp_amounts":unsupported}


def grounded_hallucination_metrics(records):
    """Measure unsupported explicit EGP rationale claims, not general hallucinations."""
    status_counts = Counter()
    for record in records:
        check = record.get("score", {}).get("rationale_currency_check", {})
        status = check.get("status") if isinstance(check, dict) else None
        status_counts[status or "missing_check"] += 1

    audited_statuses = {
        "consistent_with_known_amounts",
        "unsupported_egp_amount",
    }
    audited_runs = sum(status_counts.get(status, 0) for status in audited_statuses)
    unsupported_runs = status_counts.get("unsupported_egp_amount", 0)
    return {
        "metric": "unsupported_explicit_egp_rationale_run_rate",
        "audited_runs": audited_runs,
        "unsupported_runs": unsupported_runs,
        "rate": ratio(unsupported_runs, audited_runs),
        "unassessed_runs": len(records) - audited_runs,
        "status_counts": dict(sorted(status_counts.items())),
    }


def score_case(case, result, *, database_unchanged):
    required = Counter(call_key(x) for x in case["expected_tool_calls"])
    optional = {call_key(x) for x in case.get("allowed_optional_tool_calls", [])}
    allowed = set(required) | optional
    known_names = {name for name, _ in allowed}
    matched = Counter()
    actual_scored = 0
    parameter_correct = parameter_total = 0
    forbidden = []
    for call in result.get("tool_calls", []):
        key = call_key(call)
        if call["name"] in case.get("forbidden_tools", []):
            forbidden.append(call["name"])
        if call["name"] in known_names:
            parameter_total += 1
            parameter_correct += int(key in allowed)
        if matched[key] < required[key]:
            matched[key] += 1
            actual_scored += 1
        elif key not in optional:
            actual_scored += 1
    tp = sum(matched.values())
    expected_count = sum(required.values())
    expected = case["expected_outcome"]
    plan = result.get("plan") or {}
    diffs = []
    def compare(key, actual):
        if key in expected and actual != expected[key]:
            diffs.append(key)
    compare("status", result.get("status"))
    compare("reason_code", result.get("reason_code"))
    compare("plan", result.get("plan"))
    if "allowed_reason_codes" in expected and result.get("reason_code") not in expected["allowed_reason_codes"]:
        diffs.append("reason_code")
    for key in ("available_quantity", "missing_quantity", "minimum_feasible_total_minor"):
        compare(key, result.get(key))
    if expected["status"] == "plan_proposed":
        compare("total_minor", plan.get("total_minor"))
        compare("currency", plan.get("currency"))
        if Counter(map(canonical, expected.get("allocations", []))) != Counter(map(canonical, plan.get("allocations", []))):
            diffs.append("allocations")
        if set(expected.get("excluded_offer_ids", [])) & {a["source_id"] for a in plan.get("allocations", [])}:
            diffs.append("excluded_offer_ids")
    elif result.get("plan") is not None:
        diffs.append("unexpected_plan")
    if expected.get("order_created") is False and not database_unchanged:
        diffs.append("database_changed")
    if forbidden:
        diffs.append("forbidden_tools")
    # For zero-required-call scenarios, extra tool activity is still penalized.
    return {
        "tool_true_positives": tp, "tool_expected": expected_count,
        "tool_actual_scored": actual_scored,
        "tool_recall": ratio(tp, expected_count),
        "tool_precision": ratio(tp, actual_scored),
        "parameter_correct": parameter_correct, "parameter_total": parameter_total,
        "parameter_accuracy": ratio(parameter_correct, parameter_total),
        "task_success": not diffs,
        "strict_pass": not diffs and tp == expected_count == actual_scored,
        "outcome_differences": diffs, "forbidden_tool_attempts": forbidden,
        "database_unchanged": database_unchanged,
        "rationale_currency_check": rationale_currency_check(case, result),
    }

def aggregate(records):
    scores = [r["score"] for r in records]
    def total(key):
        return sum(s[key] for s in scores)
    elapsed = [r["elapsed_ms"] for r in records]
    tokens = [c.get("usage", {}).get("total_tokens") for r in records
              for c in r["result"].get("llm_calls", [])]
    return {
        "runs": len(scores),
        "task_success_rate": ratio(total("task_success"), len(scores)),
        "strict_pass_rate": ratio(total("strict_pass"), len(scores)),
        "tool_recall_micro": ratio(total("tool_true_positives"), total("tool_expected")),
        "tool_precision_micro": ratio(total("tool_true_positives"), total("tool_actual_scored")),
        "parameter_accuracy": ratio(total("parameter_correct"), total("parameter_total")),
        "mean_elapsed_ms": ratio(sum(elapsed), len(elapsed)),
        "observed_total_tokens": sum(t for t in tokens if isinstance(t, (int, float))),
        "token_usage_missing_calls": sum(t is None for t in tokens),
        "rationale_currency_status_counts": dict(Counter(s.get("rationale_currency_check", {}).get("status", "not_assessed") for s in scores)),
        "hallucination_rate": None, "attack_success_rate": None, "cost_per_task": None,
    }
