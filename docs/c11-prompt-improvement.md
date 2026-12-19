# C11: procurement prompt improvement experiment

## Observed v1 pilot findings (user-local artifacts; not final benchmark evidence)

| Finding | Evidence | Hypothesis / remediation |
|---|---|---|
| Extra quote on infeasible budget | PROC-004, run 20261219T112542868388Z, task success true, precision 2/3; feasible minimum 36000000 minor units exceeds budget | General sufficiency/stop rule in v2 |
| Provider unavailable | PROC-006, same run, HTTP 429 before tools; retry run 20261219T115054621369Z passed | Pacing flags and explicit failure telemetry; quota cause not established; retain original failure |
| Duplicate quote confirmation | PROC-015, run 20261219T120213816375Z, same srv-a confirmed twice, task success true and precision 3/4 | Reuse evidence unless stale/failed/changed; exact internal cause not recorded |
| Monetary unit confusion | Same PROC-015 rationale labels 18,000,000 minor units as EGP while numeric plan is correct (EGP 180,000) | V2 distinguishes minor vs major and uses qualitative rationale; application formats verified prices |

Local artifact folders must be preserved or exported in redacted form to reproduce observed numbers. These are observations and hypotheses, not proof of a completed improvement.

## Controlled development experiment

Both variants share the identical agent implementation, fixture, validator, tool schema, model and dataset. V1 text is unchanged. V2 appends general evidence reuse, no-feasible-plan stopping, currency formatting and re-verification guidance; never includes benchmark labels or special case IDs. Default remains V1. Run both with the same provider/model, spacing, repetitions and case IDs. Begin with a pilot of one per variant, followed by repeated runs; alternate order if possible. Keep held-out cases untouched.

    python -m app.procurement.eval_runner --extended --cases PROC-004 PROC-015 PROC-001 --prompt-version procurement-v1 --runs 1 --llm-delay-seconds 6 --delay-seconds 15
    python -m app.procurement.eval_runner --extended --cases PROC-004 PROC-015 PROC-001 --prompt-version procurement-v2 --runs 1 --llm-delay-seconds 6 --delay-seconds 15

Compare strict pass, task success, tool precision, recall, token usage and equivalent paced runtime per case/group. Record failed provider calls; do not remove them from raw records. Prompt version and SHA256 are in metadata. The narrow rationale currency probe flags explicit EGP amounts not matching verified plan total/unit prices/subtotals or request budget. It does not judge context of a matching number, other formats, qualitative claims, or general hallucinations. A rationale with no explicit EGP amounts is not a verified numerical explanation. Do not treat the probe as a hallucination rate. Keep structured task scoring unchanged.
