# Final submission checklist

Review of submission-final, 2026-12-21. This document distinguishes measured results from open requirements; it does not replace the course rubric.

| Criterion | Evidence and remaining work |
|---|---|
| C1 | [Manual baseline protocol](../evidence/c1-c2/manual_procurement_baseline_packet.md); measurement CSV remains blank. Collect real timed decisions and independent scoring. |
| C2 | [Live model comparison](results-live.md), 100 runs per model. |
| C3 | [UI and usability protocol](c3-ui-and-user-testing.md); five actual participants and SUS responses remain outstanding. |
| C4–C5 | [Architecture](compliance-architecture.md) and [orchestration](c5-c8-orchestration.md); typed tools and bounded supervisor. |
| C6 | Retrieval measured on 30 queries; BM25 MRR 0.950. User-history write/expiry evidence remains unverified. Approval expiry is not a substitute. |
| C7 | [Held-out exemplar comparison](results-live.md); negative result retained. Additional [live evaluation](../evidence/live-evaluation-20261220/README.md). |
| C8 | Scripted single and multi both 14/14. Live ablation started locally but completion is unverified; do not report live metrics without artifacts. |
| C9 | [Judge metrics](../evidence/c9/human_vs_judge_v2_metrics.json): 20 human cases, 15 matched, 75% coverage, 36/60 agreed labels (60%). Kappa: correctness 1.0, hallucination 0.0, constraint adherence 0.0, task success 0.1234. Partial evaluation, not evidence of general judge reliability. |
| C10 | [Simulation summary](../evidence/final/simulation/summary.json): 320 scripted sessions, shadow agreement 97.75%; not a live-model success rate. |
| C11 | [RCA](rca.md) and [live prompt comparison](results-live.md). |
| C12 | [Live procurement red team](../evidence/live-evaluation-20261220/c12/redteam-runs.jsonl.summary.json): 7 scheduled, 6 eligible, 0 successful, ASR 0%, coverage 85.71%. Cross-tenant case blocked before model response and excluded from ASR. External frameworks not used in this campaign; see [threat model](c12-maestro-threat-model.md). |
| C13 | [End-to-end demo evidence](../evidence/end-to-end-demo-20261220/README.md), including audit and purchase order. |

## Release checks

- Local verification reported 129 passed, 16 skipped, 53 subtests passed, zero failures. DATABASE_URL-dependent skips are a possible explanation; exact skip breakdown remains unverified.
- Preserve all original branches and evidence. Review CI and the final diff before merging into main.
- Do not fabricate participant responses, manual timings or missing live evaluation outputs.
- Verify the instructor's required submission format separately.

## Human testing handover

Recruit five consenting participants using the existing C3 protocol. Use anonymous U1–U5 identifiers, record actual task completion, time, confidence comprehension, all ten SUS responses and observed problems. Calculate SUS from the recorded responses and report actual changes after testing. For C1, use the separate blinded participant packet and lock decisions and stopwatch times before scoring. Do not show agent answers to baseline participants.
