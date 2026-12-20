"""Offline drift, shadow, and canary checks using synthetic fixture data."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.simulator.drift import detect_drift
from app.simulator.monitoring_demo import (
    canary_demo,
    load_saved_metrics,
    shadow_demo,
)


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "procurement" / "fixtures" / "monitoring_metrics.json"


def load_synthetic_metrics():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    baseline_fixture = fixture["baseline"]
    rows = []
    for repetition in range(baseline_fixture["runs"]):
        rows.append({
            "group": "ordinary",
            "score": {
                "task_success": (
                    repetition < baseline_fixture["task_successes"]
                ),
            },
            "result": {
                "status": (
                    "escalated"
                    if repetition < baseline_fixture["escalations"]
                    else "plan_proposed"
                ),
            },
            "elapsed_ms": (
                baseline_fixture["latency_repeat_ms"]
                if repetition < baseline_fixture["latency_repeat_count"]
                else baseline_fixture["latency_last_ms"]
            ),
        })

    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        runs_path = folder / "synthetic_runs.jsonl"
        runs_path.write_text(
            "\n".join(json.dumps(row) for row in rows) + "\n",
            encoding="utf-8",
        )
        alerts_path = folder / "synthetic_alerts.json"
        alerts_path.write_text(
            json.dumps({
                "data": {
                    "alerts": [{
                        "labels": {"alertname": "HighEscalationRate"},
                        "value": fixture["simulated_escalation_rate"],
                    }],
                },
            }),
            encoding="utf-8",
        )
        return load_saved_metrics(runs_path, alerts_path)


class MonitoringTests(unittest.TestCase):
    def test_detects_escalation_drift_from_synthetic_fixture(self):
        baseline, simulated = load_synthetic_metrics()
        report = detect_drift(baseline, simulated)
        escalation = next(
            item for item in report["findings"]
            if item["metric"] == "escalation_rate"
        )

        self.assertEqual(baseline["runs"], 50)
        self.assertEqual(baseline["task_success_rate"], 1.0)
        self.assertEqual(baseline["escalation_rate"], 0.1)
        self.assertAlmostEqual(baseline["mean_latency_ms"], 19390.86)
        self.assertAlmostEqual(
            simulated["escalation_rate"], 0.3076923076923077
        )
        self.assertAlmostEqual(escalation["increase"], 0.20769230769230773)
        self.assertTrue(report["drift_detected"])

    def test_shadow_and_canary_are_offline_and_do_not_deploy(self):
        metrics = load_synthetic_metrics()
        with patch(
            "app.simulator.monitoring_demo.load_saved_metrics",
            return_value=metrics,
        ):
            shadow = shadow_demo()
            canary = canary_demo()

        self.assertFalse(shadow["production_traffic_used"])
        self.assertFalse(shadow["candidate_decision_applied"])
        self.assertFalse(canary["production_traffic_used"])
        self.assertFalse(canary["deployment_performed"])
        self.assertEqual(canary["gate"], "hold")
        self.assertEqual(
            canary["unassessed_metrics"],
            ["task_success_rate", "mean_latency_ms"],
        )
        self.assertTrue(canary["drift"]["drift_detected"])

    def test_thresholds_leave_small_changes_unflagged(self):
        report = detect_drift(
            {
                "task_success_rate": 0.95,
                "escalation_rate": 0.10,
                "mean_latency_ms": 100,
            },
            {
                "task_success_rate": 0.90,
                "escalation_rate": 0.15,
                "mean_latency_ms": 149,
            },
        )

        self.assertFalse(report["drift_detected"])
        self.assertEqual(report["findings"], [])

    def test_documented_drift_thresholds_trigger_at_boundaries(self):
        report = detect_drift(
            {
                "task_success_rate": 0.90,
                "escalation_rate": 0.10,
                "mean_latency_ms": 100,
            },
            {
                "task_success_rate": 0.80,
                "escalation_rate": 0.20,
                "mean_latency_ms": 150,
            },
        )

        self.assertEqual(
            {finding["metric"] for finding in report["findings"]},
            {
                "task_success_rate",
                "escalation_rate",
                "mean_latency_ms",
            },
        )


if __name__ == "__main__":
    unittest.main()
