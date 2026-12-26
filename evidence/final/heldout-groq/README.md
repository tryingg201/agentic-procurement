# Groq Live Held-out Evaluation

Separate GPT-OSS-20B evaluation using procurement-v2,
the original dataset and isolated database.

- All five held-out cases covered (100%).
- Three repetitions per case; 15/25 planned runs (60%).
- Task success: 12/15 (80%).
- Strict pass: 9/15 (60%).
- Tool recall: 100%.
- Tool precision: 93.33%.
- Parameter accuracy: 100%.
- 90 model requests and 191,870 observed tokens.
- Zero provider-error runs.

PROC-005 achieved the expected task outcome but failed
strict evaluation in all three repetitions. PROC-018
reached STEP_LIMIT in all three repetitions. The remaining
three cases passed strictly in every repetition.

Gemini results are separate. No held-out prompt tuning
was performed. Evaluation stopped after three balanced
repetitions due to provider quota.

## Evidence and reproduction

The root artifacts preserve the first two repetitions.
round3/ preserves the continuation experiment as executed.
combined_runs.jsonl and combined_summary.json contain the
combined 15 assessable records.

Use an isolated seeded database on port 5434, valid Groq
credentials and a disposable experiment/heldout-groq worktree.
Run the following from the repository root:

    python evidence/final/heldout-groq/run_heldout_groq.py 2
    python evidence/final/heldout-groq/round3/run_heldout_groq_round3.py 3

Sufficient provider quota is required for both stages.
