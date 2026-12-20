"""Offline shadow/canary demonstrations from saved simulator evidence."""
import argparse
import json
from pathlib import Path

from app.simulator.drift import detect_drift


BASELINE_RUNS = Path(
    "artifacts/procurement/20261219T141510872479Z/runs.jsonl"
)
SIMULATOR_ALERTS = Path("evidence/alerts_firing.json")


def load_saved_metrics(
    baseline_runs=BASELINE_RUNS,
    simulator_alerts=SIMULATOR_ALERTS,
):
    rows = [
        json.loads(line)
        for line in Path(baseline_runs)
        .read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    baseline_rows = [
        row for row in rows
        if row.get("group") == "ordinary"
    ]
    if not baseline_rows:
        raise RuntimeError("No ordinary baseline runs found")

    baseline = {
        "task_success_rate": sum(
            bool(row["score"]["task_success"])
            for row in baseline_rows
        ) / len(baseline_rows),
        "escalation_rate": sum(
            row["result"].get("status") == "escalated"
            for row in baseline_rows
        ) / len(baseline_rows),
        "mean_latency_ms": sum(
            row["elapsed_ms"] for row in baseline_rows
        ) / len(baseline_rows),
        "runs": len(baseline_rows),
    }

    snapshot = json.loads(
        Path(simulator_alerts)
        .read_text(encoding="utf-8-sig")
    )
    active_alerts = snapshot.get("data", {}).get("alerts", [])
    escalation_alert = next(
        (
            alert for alert in active_alerts
            if alert.get("labels", {}).get("alertname")
            == "HighEscalationRate"
        ),
        None,
    )
    if escalation_alert is None:
        raise RuntimeError(
            "Saved simulator evidence has no HighEscalationRate signal"
        )
    simulated = {
        "escalation_rate": float(escalation_alert["value"]),
    }
    return baseline, simulated


def shadow_demo():
    baseline, simulated = load_saved_metrics()
    return {
        "mode": "shadow",
        "evidence_type": "saved simulator alert snapshot",
        "production_traffic_used": False,
        "candidate_decision_applied": False,
        "baseline_metrics": baseline,
        "simulated_metrics": simulated,
        "drift": detect_drift(baseline, simulated),
    }


def canary_demo():
    baseline, simulated = load_saved_metrics()
    drift = detect_drift(baseline, simulated)
    required_metrics = (
        "task_success_rate",
        "escalation_rate",
        "mean_latency_ms",
    )
    unassessed = [
        metric for metric in required_metrics
        if metric not in baseline or metric not in simulated
    ]
    return {
        "mode": "canary",
        "evidence_type": "saved simulator alert snapshot",
        "production_traffic_used": False,
        "deployment_performed": False,
        "gate": (
            "hold"
            if drift["drift_detected"] or unassessed
            else "would_allow"
        ),
        "unassessed_metrics": unassessed,
        "baseline_metrics": baseline,
        "simulated_metrics": simulated,
        "drift": drift,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--mode",
        choices=("shadow", "canary", "both"),
        default="both",
    )
    args = parser.parse_args()
    reports = []
    if args.mode in ("shadow", "both"):
        reports.append(shadow_demo())
    if args.mode in ("canary", "both"):
        reports.append(canary_demo())
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
