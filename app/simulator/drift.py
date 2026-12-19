"""Threshold-based operational drift checks for offline monitoring exercises."""
import math


THRESHOLDS = {
    "task_success_drop": 0.10,
    "escalation_rate_increase": 0.10,
    "escalation_rate_ceiling": 0.20,
    "mean_latency_increase_ratio": 0.50,
}


def _number(metrics, name):
    value = metrics.get(name)
    if value is None:
        return None
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite non-negative number")
    if name in ("task_success_rate", "escalation_rate") and value > 1:
        raise ValueError(f"{name} must be between 0 and 1")
    return value


def detect_drift(baseline, candidate):
    """Compare available metrics; absent candidate metrics remain unassessed."""
    findings = []
    baseline_success = _number(baseline, "task_success_rate")
    candidate_success = _number(candidate, "task_success_rate")
    if (
        baseline_success is not None
        and candidate_success is not None
        and baseline_success - candidate_success + 1e-12
        >= THRESHOLDS["task_success_drop"]
    ):
        findings.append({
            "metric": "task_success_rate",
            "baseline": baseline_success,
            "candidate": candidate_success,
            "threshold": THRESHOLDS["task_success_drop"],
            "direction": "drop",
        })

    baseline_escalation = _number(baseline, "escalation_rate")
    candidate_escalation = _number(candidate, "escalation_rate")
    if baseline_escalation is not None and candidate_escalation is not None:
        increase = candidate_escalation - baseline_escalation
        if (
            increase + 1e-12
            >= THRESHOLDS["escalation_rate_increase"]
            or candidate_escalation
            > THRESHOLDS["escalation_rate_ceiling"]
        ):
            findings.append({
                "metric": "escalation_rate",
                "baseline": baseline_escalation,
                "candidate": candidate_escalation,
                "increase": increase,
                "increase_threshold": THRESHOLDS[
                    "escalation_rate_increase"
                ],
                "ceiling": THRESHOLDS["escalation_rate_ceiling"],
            })

    baseline_latency = _number(baseline, "mean_latency_ms")
    candidate_latency = _number(candidate, "mean_latency_ms")
    latency_drift = False
    if baseline_latency is not None and candidate_latency is not None:
        if baseline_latency == 0:
            latency_drift = candidate_latency > 0
        else:
            latency_drift = candidate_latency >= baseline_latency * (
                1 + THRESHOLDS["mean_latency_increase_ratio"]
            )
    if latency_drift:
        findings.append({
            "metric": "mean_latency_ms",
            "baseline": baseline_latency,
            "candidate": candidate_latency,
            "increase_ratio": (
                candidate_latency / baseline_latency - 1
                if baseline_latency else None
            ),
            "threshold_ratio": THRESHOLDS[
                "mean_latency_increase_ratio"
            ],
        })

    return {
        "drift_detected": bool(findings),
        "thresholds": dict(THRESHOLDS),
        "findings": findings,
    }
