# Groq Live Held-out Evaluation

A separate live evaluation was conducted using openai/gpt-oss-20b
with procurement-v2, the original dataset and an isolated database.

- Unique held-out case coverage: 5/5 (100%).
- Repetitions: 2 per case.
- Assessable runs: 10/10.
- Original target: 25 runs; coverage of planned runs: 40%.
- Task success: 8/10 (80%).
- Strict pass: 6/10 (60%).
- Tool recall: 100%.
- Tool precision: 93.33%.
- Parameter accuracy: 100%.
- Model requests: 60.
- Observed tokens: 127,456.
- Provider errors: 0.

PROC-005 achieved the expected task outcome but failed strict
evaluation in both repetitions. PROC-018 reached STEP_LIMIT in
both repetitions. All other cases passed strictly.

The experiment stopped at two balanced repetitions because of
the available request budget. No held-out prompt tuning was
performed. Gemini and Groq results remain separate.

## Reproduction

Use a disposable experiment/heldout-groq worktree, an isolated
seeded PostgreSQL database on port 5434, valid Groq credentials,
and sufficient provider quota.

From the repository root:

    python evidence/final/heldout-groq/run_heldout_groq.py 2

The runner preserves completed results and enforces a request budget.

This is a partial repeated live held-out evaluation, not the
original full five-repetition benchmark.
