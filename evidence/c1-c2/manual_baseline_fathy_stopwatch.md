# Manual baseline — per-case stopwatch run (participant F, project developer)

Run on 2026-12-20, about 19:15–19:41 Cairo time, with the blinded participant packet
(`manual_procurement_baseline_packet.md`). Each case was timed separately with a phone stopwatch (lap per case);
the lap screenshot is the source of the times below. Decisions were written down before any correctness review.

| Case | Time (s) | Decision | Cost (EGP) |
|---|---:|---|---:|
| PROC-003 | 59 | 5 from stock | 0 |
| PROC-002 | 120 | 12 lap-b + 8 lap-c | 588,000 |
| PROC-004 | 66 | reject, over budget | 0 |
| PROC-022 | 118 | 1 from stock + 2 srv-c | 400,000 |
| PROC-001 | 75 | 4 from stock + 6 lap-a | 144,000 |
| **Total** | **438 (7 min 18 s)** | **mean 87.6 s per case** | |

Correctness was scored after all five times were locked, against `evals/procurement/cases.jsonl`: 5/5 correct
decisions and costs, 5/5 constraint-adherent. For PROC-022 and PROC-001 the participant stated the stock
allocation verbally when asked after the run; it is recorded here.

**Limitations (read before comparing).** The participant is a project developer with prior familiarity with the
data, so this is a pilot, not an independent baseline. An AI assistant explained the general method (stock first,
then active and on-time suppliers, cheapest first, compare with budget) before the run, but gave no case answers
and did not see or compute decisions. n = 5 cases, one participant. The AI assistant typed the CSV from the
participant's stated decisions and stopwatch laps; the PROC-001 cost was recomputed by the participant after a
laptop restart lost the original note.

**Comparison with the agent.** Live compliance runs with qwen3.5:4b took a median of 5.6 s per task
(`docs/results-live.md`); procurement live timings are in `evidence/live-evaluation-20261220/`. On these five
cases the developer needed about 88 s per case, roughly an order of magnitude slower, with equal correctness.
