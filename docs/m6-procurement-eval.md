# M6.1–M6.2: development pilot

Run from repository root on the **isolated M1 synthetic database**, no concurrent writers, with the existing DB password and model environment set. M1 checks must pass first. Runner hashes the complete procurement table snapshot before and after each trial and aborts on a change. It uses read-only tools so an unchanged verified fixture is reused instead of deleting/reseeding tables. This does not independently certify that the initial DB matches seed SQL; use the fresh seeded demo DB. Do not use company/production data.

    python -m unittest discover -s tests/procurement -p "test_eval_metrics.py" -v
    python -m app.procurement.eval_runner --runs 1

Default five development cases: 001, 002, 003, 004, 006. Specify a subset via --cases PROC-001 PROC-002. Held-out, adversarial, injected-fault and history-result cases are explicitly rejected at this milestone; no final report claims for them.

One JSONL row per actual run and summary/metadata are saved under ignored artifacts/procurement/<run_id>/. Exact required calls are matched once, optional exact calls are ignored in precision denominator; extra and duplicate required calls reduce precision. Parameter accuracy is the share of calls with known expected/optional names using any exact allowed parameters. Null means undefined (zero denominator) or not assessed. A strict pass requires correct outcome, required tool recall, no excess calls, no forbidden calls and unchanged DB. Task success is the outcome check (not strict tool matching). No hallucination, secret attack rate, cost or judge metrics are invented. Runtime includes MCP startup/teardown and agent work, not pre/post snapshots. Observed token count is partial if usage missing. Known environment secrets redacted from saved results; synthetic data only.

This is a procurement pilot, not Fathy's compliance evaluator and not the full C9 benchmark. Align case/run schemas during integration. Fault instrumentation, security checks, held-out execution and per-task cost are later steps.

## Selective held-out retry

From the repository root in PowerShell, validate the original held-out artifact and current isolated runtime configuration without making model calls:

    python -m app.procurement.eval_heldout --final --only-failed-from "artifacts\procurement\heldout-20261219T162713990301Z" --dry-run

After the Gemini quota resets, run the retry without `--dry-run`. The runner replaces only original `MODEL_UNAVAILABLE` case/repetition runs; retry results are written to `runs.jsonl` and `summary.json`, with the combined 25-run result written separately to `combined_runs.jsonl` and `combined_summary.json`. Provider-unavailable retries are listed as unresolved and excluded from evaluation metrics. The frozen `procurement-v2` prompt, dataset, model, and isolated database fixture must match the source artifact.
