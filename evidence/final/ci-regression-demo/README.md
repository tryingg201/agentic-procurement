# CI Regression Gate Verification

## Objective

Verify that the existing compliance evaluation gate detects
a deliberate regression and passes again after recovery.

## Experiment

- 20 development cases, five repetitions per case.
- Three phases, 300 evaluation runs in total.
- Scripted model, isolated PostgreSQL database.
- No hosted LLM API calls.

| Metric | Baseline | Regression | Recovery |
|---|---:|---:|---:|
| Task success | 100% | 95% | 100% |
| Strict pass | 100% | 10% | 100% |
| Tool recall | 100% | 80% | 100% |
| Tool precision | 100% | 100% | 100% |
| Observed exit code | 0 | 1 | 0 |

The negative control removed the mandatory get_budget call
from the scripted compliance model. The original source
was restored after the experiment.

## Reproduction

Use an isolated development database and disposable worktree.

Run the following command for the baseline:

    python -m app.compliance.eval_runner --model scripted --split development --runs 5 --gate evals/compliance/gate.json

Apply deliberate_regression.patch in the disposable worktree
and repeat the command. The gate should reject the regression.

Reverse the patch and repeat the command to verify recovery.

## Conclusion

Task success alone is insufficient. The regression retained
95% task success while tool recall fell to 80% and strict
pass fell to 10%. The evaluation gate correctly rejected it.

## Limitations

This is a local CI-equivalent scripted regression experiment,
not a live-model benchmark or a GitHub branch-protection test.
