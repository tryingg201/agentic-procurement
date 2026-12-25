# C3 — Assisted developer usability pilot

Participant: D1, project developer. One participant, not an independent user. Duration: 7 minutes, self-reported. Scripted demo mode, except an accidental live-mode attempt. The participant received step-by-step AI assistance; this is not an unassisted usability study.

| Task | Observed result |
|---|---|
| 1 | Laptop request, 4 inventory + 6 lap-a, EGP 144000; waiting for manager approval. |
| 2 | Participant quoted confidence explanation and approval requirement, then confirmed understanding. Self-reported comprehension. |
| 3 | req-ui-5608925a: manager approval followed by Order placed in demo. |
| 4 | First attempt in live mode returned generic error, no order reported; request req-ui-2acac133 displayed None. After switching to scripted with assistance, req-ui-35276c96 escalated for budget infeasibility. |
| 5 | Two switches, EGP 70000, supplier vendor-c not approved and departmental remaining budget exceeded; escalation to finance_director. Two switch requests visible in history. |
| 6 | req-ui-5de3024e: five inventory monitors, zero purchase cost; suggestion generated, then submitted and displayed Waiting for human approval. |

All six tasks completed with assistance and retry; not a first-attempt or unassisted completion rate. Evidence basis: screenshots and participant messages in the assisted test conversation; screenshots are not bundled in this file.

## SUS
Raw responses (1–5): 3, 2, 3, 3, 4, 1, 3, 1, 3, 2.
Adjusted item contributions: 2, 3, 2, 2, 3, 4, 2, 4, 2, 3.
Sum: 27. SUS: 67.5/100 (27 × 2.5).

Participant feedback (translated from Egyptian Arabic): "It still needs more data and more options, but this is a demo."

## Findings and follow-up
- Expand demo data and product choices, per participant feedback.
- Investigate live-mode provider/model configuration (UI showed groq/qwen3.5:4b); root cause not verified.
- Preserve explicit failed request status rather than displaying None.
- Improve escalation summary to distinguish request budget from remaining departmental budget and surface all relevant policy violations.
- No implementation changes or post-fix retest performed in this pilot.
- Formal five-user study remains outstanding; do not generalize this developer's SUS score or count as five independent users.
