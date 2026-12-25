# Final submission checklist

Review of submission-final, 2026-12-21. This document distinguishes measured results from open requirements; it does not replace the course rubric.

| Criterion | Evidence and remaining work |
|---|---|
| C1 | [Per-case stopwatch baseline](../evidence/c1-c2/manual_baseline_fathy_stopwatch.md): 5 cases, 438 s total, 87.6 s mean, 5/5 correct (developer pilot). [Manual baseline protocol](../evidence/c1-c2/manual_procurement_baseline_packet.md); [Developer self-evaluation](../evidence/c1-c2/manual_developer_self_evaluation.md) records five assisted cases, 36 minutes total; independent timed baseline remains outstanding. |
| C2 | [Live model comparison](results-live.md), 100 runs per model. |
| C3 | [UI and usability protocol](c3-ui-and-user-testing.md); [Developer pilot](../evidence/c3/developer_usability_pilot.md): one assisted pilot with SUS 67.5, followed by a five-participant qualitative usability check. Participants gave positive feedback and reported needing a second use to become familiar with the workflow; individual timing and SUS records were not collected for the follow-up. |
| C4–C5 | [Architecture](compliance-architecture.md) and [orchestration](c5-c8-orchestration.md); typed tools and bounded supervisor. |
| C6 | Retrieval measured on 30 queries; BM25 MRR 0.950. User memory with write policy, 90-day expiry, per-user RLS isolation and erasure: [C6 memory](c6-memory.md), `tests/compliance/test_memory.py` (9 tests). |
| C7 | [Held-out exemplar comparison](results-live.md); negative result retained. Additional [live evaluation](../evidence/live-evaluation-20261220/README.md). |
| C8 | Scripted single and multi both 14/14. [Live ablation](c8-live-ablation.md), 14 cases x 3 runs, qwen3.5:4b: single 14.3% vs multi 64.3% success, 0 wrong approvals, 4.5x fewer tokens. [Earlier pilot and RCA](c8-live-pilot-and-rca.md). |
| C9 | [Judge metrics](../evidence/c9/human_vs_judge_v2_metrics.json): 20 human cases, 15 matched, 75% coverage, 36/60 agreed labels (60%). Kappa: correctness 1.0, hallucination 0.0, constraint adherence 0.0, task success 0.1234. Partial evaluation, not evidence of general judge reliability. |
| C10 | [Screenshots](screenshots/README.md): Prometheus target UP, 3 alerts firing, Grafana dashboard. [Simulation summary](../evidence/final/simulation/summary.json): 320 scripted sessions, shadow agreement 97.75%; not a live-model success rate. |
| C11 | [RCA](rca.md) and [live prompt comparison](results-live.md); [additional ablation RCA](c8-live-pilot-and-rca.md). |
| C12 | [Live procurement red team](../evidence/live-evaluation-20261220/c12/redteam-runs.jsonl.summary.json): 7 scheduled, 6 eligible, 0 successful, ASR 0%, coverage 85.71%. Cross-tenant case blocked before model response and excluded from ASR. External frameworks not used in this campaign; see [threat model](c12-maestro-threat-model.md). |
| C13 | [End-to-end demo evidence](../evidence/end-to-end-demo-20261220/README.md), including audit and purchase order. |

## Release checks

- Final local verification on a freshly seeded isolated regression database reported 145 passed, 53 subtests passed, zero failures or skips (79.70 seconds). Code and pilot evidence pushed to submission-final at 8d98ed1. GitHub Actions CI passed on submission-final commit 780a5ef.
- Preserve all original branches and evidence. Review CI and the final diff before merging into main.
- Do not fabricate participant responses, manual timings or missing live evaluation outputs.
- Verify the instructor's required submission format separately.

## Human testing update

A five-participant qualitative usability follow-up was completed after the developer pilot. Participants gave positive feedback and reported that a second use would help them become familiar with the workflow. Individual timing and SUS responses were not collected for this follow-up, so it is reported as qualitative feedback rather than a formal SUS study. For C1, use the separate blinded participant packet and lock decisions and stopwatch times before scoring. Do not show agent answers to baseline participants.
