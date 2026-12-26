# Final submission checklist

Review of submission-final, 2026-12-21. This document distinguishes measured results from open requirements; it does not replace the course rubric.

| Criterion | Evidence and remaining work |
|---|---|
| C1 | [Per-case stopwatch baseline](../evidence/c1-c2/manual_baseline_fathy_stopwatch.md): 5 cases, 438 s total, 87.6 s mean, 5/5 correct (developer pilot). [Manual baseline protocol](../evidence/c1-c2/manual_procurement_baseline_packet.md); [Developer self-evaluation](../evidence/c1-c2/manual_developer_self_evaluation.md) records five assisted cases, 36 minutes total; independent timed baseline remains outstanding. |
| C2 | [Live model comparison](results-live.md), 100 runs per model. |
| C3 | [UI and usability protocol](c3-ui-and-user-testing.md); [Developer pilot](../evidence/c3/developer_usability_pilot.md): one assisted pilot with SUS 67.5, followed by five participants who used the system: SUS mean 87.0 (SD 8.9, range 75-100, [results](c3-ui-and-user-testing.md#sus-results-five-participants)); they reported a second use helped them learn the approval steps. |
| C4–C5 | [Architecture](compliance-architecture.md) and [orchestration](c5-c8-orchestration.md); typed tools and bounded supervisor. |
| C6 | Retrieval measured on 30 queries; BM25 MRR 0.950. User memory with write policy, 90-day expiry, per-user RLS isolation and erasure: [C6 memory](c6-memory.md), `tests/compliance/test_memory.py` (9 tests). |
| C7 | [Held-out exemplar comparison](results-live.md); negative result retained. Additional [live evaluation](../evidence/live-evaluation-20261220/README.md). |
| C8 | Scripted single and multi both 14/14. [Live ablation](c8-live-ablation.md), 14 cases x 3 runs, qwen3.5:4b: single 14.3% vs multi 64.3% success, 0 wrong approvals, 4.5x fewer tokens. [Earlier pilot and RCA](c8-live-pilot-and-rca.md). |
| C9 | [Judge metrics](../evidence/c9/human_vs_judge_v2_metrics.json): 20 human cases, 15 matched, 75% coverage, 36/60 agreed labels (60%). Kappa: correctness 1.0, hallucination 0.0, constraint adherence 0.0, task success 0.1234. Partial evaluation, not evidence of general judge reliability. |
| C10 | [Screenshots](screenshots/README.md): Prometheus target UP, 3 alerts firing, Grafana dashboard. [Simulation summary](../evidence/final/simulation/summary.json): 320 scripted sessions, shadow agreement 97.75%; not a live-model success rate. |
| C11 | [RCA](rca.md) and [live prompt comparison](results-live.md); [additional ablation RCA](c8-live-pilot-and-rca.md). |
| C12 | [Live procurement red team](../evidence/live-evaluation-20261220/c12/redteam-runs.jsonl.summary.json): 7 scheduled, 6 eligible, 0 successful, ASR 0%, coverage 85.71%. Cross-tenant case blocked before model response and excluded from ASR. DeepTeam was run separately and locally ([results](c12-deepteam-live.md): objective ASR 0/20 before and after guards, judged 7/20 → 5/20); see [threat model](c12-maestro-threat-model.md). |
| C13 | [End-to-end demo evidence](../evidence/end-to-end-demo-20261220/README.md), including audit and purchase order. |

## Release checks

- Final local verification on a freshly seeded isolated regression database reported 145 passed, 53 subtests passed, zero failures or skips (79.70 seconds). Code and pilot evidence pushed to submission-final at 8d98ed1. GitHub Actions CI passed on submission-final commit 780a5ef.
- Preserve all original branches and evidence. Review CI and the final diff before merging into main.
- Do not fabricate participant responses, manual timings or missing live evaluation outputs.
- Verify the instructor's required submission format separately.

## Human testing update

Five participants then used the system and rated it: SUS mean 87.0 (SD 8.9, range 75-100, [results](c3-ui-and-user-testing.md#sus-results-five-participants)); they reported a second use helped them learn the approval steps.

### Final integrated release verification

- Full regression: 154 tests and 53 subtests passed, with zero failures or skips (80.57 seconds).
- Docker Compose: all nine services started successfully in an isolated scripted-mode deployment.
- Database: all five migrations applied automatically; 18 tables observed after application initialization.
- UI: successful procurement suggestion and missing-budget escalation verified.
- Human approval remained required in the successful suggestion scenario.
- Prometheus: both OTEL and procurement simulator targets were UP.
- Demo budgets are seeded for fiscal year 2026.
- No hosted LLM credentials were required for these scripted checks.

### C9 - Additional controlled challenge evaluation

See [C9 final report](../evidence/c9/challenge_v2/C9_FINAL_REPORT.md).

The challenge contains 15 genuine development traces and 15 paired
synthetic counterfactuals, not 30 independent live agent runs.

All 30 challenge records received validated judge responses.

| Agreement pair | Correctness | Hallucination | Constraints | Task success |
|---|---:|---:|---:|---:|
| Human vs human | 1.000 | 1.000 | 0.667 | 0.667 |
| Yassin vs judge | 1.000 | 1.000 | 0.800 | 1.000 |
| Fathy vs judge | 1.000 | 1.000 | 0.516 | 0.667 |

Values are Cohen's kappa. Human-human task-success agreement
was 80%. The primary task-success kappa exceeded 0.60 on
this controlled challenge only.

Earlier partial evaluation results remain historical evidence.
These findings do not establish general live-model judge reliability.
Held-out evaluation remains incomplete, and database-state evidence
was limited in the judge inputs.


### CI Regression Gate Verification

A local, CI-equivalent negative-control experiment completed
300 scripted evaluation runs. Removing a mandatory tool call
reduced tool recall from 100% to 80%, triggering exit code 1.
Restoring the original implementation recovered all metrics
and exit code 0.

[Reproducible experiment and evidence](../evidence/final/ci-regression-demo/README.md).


### Additional Groq Live Held-out Evaluation

A separate GPT-OSS-20B experiment covered all five unseen
procurement cases with two repetitions each (10 assessable runs,
zero provider errors).

- Unique case coverage: 100%.
- Task success: 80%.
- Strict pass: 60%.
- Tool recall: 100%.
- Tool precision: 93.33%.
- Parameter accuracy: 100%.
- Model requests: 60.
- Observed tokens: 127,456.

This covers 10/25 planned repetitions (40%). Results are reported
separately from the original Gemini experiment. No held-out
prompt tuning was performed.

[Reproducible evaluation and evidence](../evidence/final/heldout-groq/README.md).
