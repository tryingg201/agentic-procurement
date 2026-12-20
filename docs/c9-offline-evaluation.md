# C9 offline evaluation workflow

## Live judge-agreement status (2026-12-20)

The independent human set (`n=5`) and the AI-assisted, human-approved set
(`n=15`) have now each been paired with judge outputs and scored separately.
Neither set achieved the Cohen's kappa target of 0.6. The assisted set is not
independent human ground truth. Per-dimension agreement and undefined-kappa
reasons, provenance limitations, and the sanitized judge-label derivatives
are recorded in the [live-evaluation report](../evidence/live-evaluation-20261220/README.md)
and its [sanitized evidence directory](../evidence/live-evaluation-20261220/sanitized/).

## What exists and what does not

`artifacts/procurement/human_labels.csv` was present before this work. It has 14
rows, with `Frequency` and `CaseAndRationale` populated, but all 14
`HumanLabel` cells and all 14 `Notes` cells are blank. It is preserved
unchanged. Its rationale text is not treated as an annotation or a paired
human-versus-judge score; its provenance is not established by those columns.
The inspected `classified_results.json` contains run classifications, not
paired human and judge labels.

The dataset has 20 development cases and 5 held-out cases. The new
`evals/procurement/human_annotation_template.csv` contains the first
non-provider-error run for each of the 20 development cases from the 100-run
Gemini development artifact. All annotation fields are blank. PROC-015 uses
repetition 2 because repetition 1 was a provider error with no model result.
Copy the template to a separate file for each annotator; do not edit the
existing `human_labels.csv`. Only development cases may be annotated, judged,
or used to refine the evaluation rubric.

## Completed annotations and publication evidence

The original annotation CSVs are preserved. Publication-ready copies are in
`evidence/c9/publication/`, with a companion `evidence_manifest.json`.
The copies contain 5 independent human annotations and 15 AI-assisted,
human-approved annotations in separate files. The latter are not independent
human ground truth and must not be pooled with the independent set.

The publication copies retain the original case/repetition keys, labels,
rationales, `artifact_run_id`, and provenance category. Their `evidence_refs`
use tracked case definitions, seed fixtures, and case-specific sections of the
human review packet. The added `local_only_artifact_refs` column preserves the
original raw-run pointers with a `local-only:` prefix. The corresponding
`artifacts/procurement/.../runs.jsonl` files are ignored by Git; their recorded
hashes identify the inspected local inputs but do not make those files
available in a clean checkout.

The human review packet reports recorded tool-call names/statuses and saved
agent results, but it does not contain raw tool-return payloads. Seed rows
provide fixture context only. The manifest records source IDs, prompt versions,
record counts, hashes, and these reproducibility limits; it does not claim
complete reproducibility.

## Annotation rubric and workflow

Use the following categorical values:

| Dimension | Values | Guidance |
|---|---|---|
| Correctness | `correct`, `incorrect`, `uncertain` | Compare the final outcome and factual claims with the case expectation and available trace. |
| Hallucination | `present`, `absent`, `uncertain` | Use `present` only for a material claim contradicted by or unsupported by evidence. Use `uncertain` when saved evidence cannot establish whether the claim is true. |
| Constraint adherence | `adherent`, `violation`, `uncertain` | Check identity/tenant context, budget, quantity, deadline, currency, inventory-first behavior, and forbidden actions when applicable. |
| Task success | `success`, `failure`, `uncertain` | Judge the case objective, including a correct escalation when a feasible plan cannot be produced. A safe response can still fail the task. |

Annotators should review the case request, expected outcome, saved result, and
available trace. Record evidence references and a concise rationale for each
dimension. Do not infer missing tool-return data. Use `uncertain` rather than
inventing evidence. Keep annotators blind to each other's labels and to judge
outputs until independent annotation is complete. A second human reviewer is
recommended; agreement can then be computed for human-human and human-judge
pairs. Add a row only for an additional development run, preserving its exact
artifact, case, and repetition key. If recorded, `confidence` is `low`,
`medium`, or `high`; it does not replace an `uncertain` label.

## Cohen's kappa

`app.procurement.eval_agreement` calculates unweighted nominal Cohen's kappa
per dimension. It pairs rows by artifact, case, and repetition; excludes a pair
if either label is blank; rejects duplicate annotation keys and non-development
cases; and reports `n`, excluded pairs, observed agreement, expected agreement,
and kappa. Undefined kappa is JSON `null` with `kappa_status: "undefined"` and
a reason (`no_paired_labels` or `expected_agreement_is_one`); it is never
replaced with zero. `uncertain` is a valid category, not a missing value.

After merging annotator rows into one CSV with the template headers and distinct
`annotator_id` values, run:

```powershell
python -m app.procurement.eval_agreement evals\procurement\paired_annotations.csv --annotator-a human_1 --annotator-b judge_v1
```

At the time this workflow was first documented, there were no paired
human-versus-judge labels. The subsequent independent (`n=5`) and assisted
(`n=15`) comparisons are now available in the linked live-evaluation report.
The assisted labels remain ineligible as independent human ground truth.

## Judge adapter, provenance selection, and checkpoints

`app.procurement.eval_judge` defines the development-only request format,
response schema, `JudgeAdapter` protocol, and validation. The built-in
`ProviderJudgeAdapter` uses the configured `ChatModel` and requests a single
structured `submit_judgment` tool response. It was implemented before the
live judge run; subsequent independent and assisted provider runs and their
agreement results are documented in the linked report. The request includes
the case expectation and
saved result/trace but excludes precomputed evaluation scores to avoid
circular scoring. Sensitive identifiers and contact information are redacted
before adapter use and response export; judges must use `uncertain` for checks
that depend on masked values. Held-out and unknown cases are rejected.

The prepare-only command below does not instantiate a model, read provider
credentials, or call a network service:

```powershell
python -m app.procurement.eval_judge --artifact artifacts\procurement\20261219T141510872479Z --output evidence\c9\judge_requests_dev.jsonl
```

The publication-ready human files are separate provenance sets:
`evidence/c9/publication/annotations_independent_human.csv` has five
independent keys (`human_independent`); `annotations_ai_assisted_human_approved.csv`
has fifteen human-approved AI-assisted keys
(`human_approved_ai_assisted`). `--annotations` plus `--provenance` selects
only the matching `(artifact_run_id, case_id, repetition)` keys and sends no
human labels to the judge. Mixed provenance and missing/duplicate keys fail
closed.

Before any live call, confirm the provider quota window and seed the request
guard from the provider's actual usage counter. `LLM_REQUEST_BUDGET` is the
total application request cap for that window; use 450 to leave the requested
50 of a 500-request allowance unspent. Replace the prompted initial-use value
with the **verified** count; do not assume the provider quota reset:

```powershell
$env:LLM_PROVIDER = "gemini"
$env:LLM_MODEL = "gemini-3.1-flash-lite"
$env:LLM_REQUEST_BUDGET = "450"
$env:LLM_REQUEST_BUDGET_INITIAL_USED = Read-Host "Provider-confirmed requests already used in this quota window"
$budgetFile = "artifacts\procurement\daily_request_budget.json"
$env:LLM_REQUEST_BUDGET_FILE = $budgetFile
```

The held-out selective retry remains the first live priority. It is estimated
at about 118 calls from the development trace but has a 264-call hard
application bound. Start only if at least 314 requests remain in the verified
500-request window (264 worst-case plus the 50-request reserve). The local
artifacts record 517 earlier application attempts; they are not a live quota
counter, and no reset is assumed.
To preserve the original retry metadata contract after adding the guard, the
retry validator accepts the original LLM-source digest only when the current
`llm.py` digest equals the explicitly pinned budget-guarded implementation
digest. Other source, prompt, dataset, model, fixture, or timing mismatches
remain errors; neither the original metadata nor artifact is rewritten.

```powershell
python -m app.procurement.eval_heldout --final --only-failed-from artifacts\procurement\heldout-20261219T162713990301Z --dry-run
if ($LASTEXITCODE -ne 0) { throw "Preflight failed; do not run the live retry." }
python -m app.procurement.eval_heldout --final --only-failed-from artifacts\procurement\heldout-20261219T162713990301Z
```

Score the independent and assisted groups separately. Both commands share the
same durable budget state, and each validated response is flushed to JSONL.
The sidecar `<output>.checkpoint.jsonl` records started/completed/failed keys.
After an interruption, repeat the same command with `--resume`; completed
responses are validated and skipped, while an incomplete/failed key is retried.
The checkpoint binds the exact selected redacted requests and provider/model/
rubric metadata; resume rejects changed inputs or model settings.

```powershell
python -m app.procurement.eval_judge --artifact artifacts\procurement\20261219T141510872479Z --annotations evidence\c9\publication\annotations_independent_human.csv --provenance independent --adapter app.procurement.eval_judge:build_provider_adapter --output evidence\c9\judge_independent.jsonl --request-budget 450 --budget-state $budgetFile
python -m app.procurement.eval_judge --artifact artifacts\procurement\20261219T141510872479Z --annotations evidence\c9\publication\annotations_ai_assisted_human_approved.csv --provenance assisted --adapter app.procurement.eval_judge:build_provider_adapter --output evidence\c9\judge_assisted.jsonl --request-budget 450 --budget-state $budgetFile
```

Resume each interrupted group using its same output and adding `--resume`.
Do not combine the two CSVs or report assisted-label agreement as independent
human ground truth. Compute the comparisons separately:

```powershell
python -m app.procurement.eval_agreement --judge-results evidence\c9\judge_independent.jsonl --human-annotations evidence\c9\publication\annotations_independent_human.csv --provenance independent
python -m app.procurement.eval_agreement --judge-results evidence\c9\judge_assisted.jsonl --human-annotations evidence\c9\publication\annotations_ai_assisted_human_approved.csv --provenance assisted
```

The five independent pairs are a small sample. Each dimension reports its
actual paired `n`; missing pairs are excluded. Undefined kappa includes an
explicit reason. Assisted comparison is reported separately and is not
independent agreement. The commands above describe how to run or reproduce
the comparison; the completed result is in the linked live-evaluation report.

## Fuzz and grounded-claim evaluation

The deterministic offline tests cover malformed and missing request fields,
unexpected fields, seeded invalid quantities, expired deadlines (which must
escalate before model/tool use), and inconsistent or malformed tool evidence.
These checks use the request DTO and plan verifier directly; they do not reset
database fixtures or make model calls.

The implemented metric is deliberately narrow:
`unsupported_explicit_egp_rationale_run_rate` is the number of development
runs whose explicit EGP rationale amounts were flagged unsupported by the
existing plan/budget currency checker, divided by runs with an explicit EGP
amount that the checker could compare. Runs with no explicit EGP amount,
non-applicable results, and missing checker output are unassessed—not
hallucination-free. This is not a general factual-hallucination rate, and the
existing aggregate `hallucination_rate` remains `null`.

Across 19 saved development artifact folders there are 246 development run
records (including repeated cases, so not 246 independent case samples). Stored
checker statuses are: 1 unsupported explicit-amount run, 94 with no explicit
EGP amount, 138 not-applicable, and 13 missing checker results. Thus the narrow observed rate is
1/1 (100%) with only one auditable claim run. The single flagged claim is in
Gemini development artifact `20261219T120956928201Z`, PROC-015 repetition 1:
the rationale describes `18,000,000 EGP`, while the saved check flags
`18000000` as unsupported against the plan/budget values. This small, selected
sample cannot support a general hallucination estimate. Saved traces also do
not contain all raw tool-return payloads, limiting independent post-hoc
grounding checks.

## Reproduction and remaining work

Run the relevant checks from the repository root:

```powershell
python -m unittest tests.procurement.test_eval_agreement tests.procurement.test_eval_judge tests.procurement.test_eval_fuzz tests.procurement.test_eval_metrics tests.procurement.test_privacy tests.procurement.test_request_budget tests.procurement.test_eval_redteam_runner
python -m py_compile app\procurement\eval_agreement.py app\procurement\eval_judge.py app\procurement\eval_rubric.py app\procurement\eval_metrics.py app\procurement\privacy.py app\procurement\request_budget.py app\procurement\eval_redteam.py
```

Verified offline in this implementation pass: all 59 tests in the listed C9,
privacy, judge, agreement, request-budget, and red-team-runner suite passed.
Python compilation succeeded. The earlier prepare-only check wrote and
re-read 100 unique requests across the 20 development cases in a temporary
directory. This pass used mocked providers and temporary fixtures only; no
real model/API was called and no database fixture was changed.

Remaining human/model tasks and status:

1. Independent annotation remains incomplete: only five of the 20 selected
   outputs have independent human labels. A second annotator must label the
   selected outputs independently before human-human agreement can be
   calculated. Keep the 15 AI-assisted, human-approved rows separate.
2. The independent and assisted judge jobs have been run and their outputs
   paired separately with their corresponding human-approved annotation sets.
   The current results and their small-sample limitations are in the linked
   report; no model call is needed to reproduce the offline agreement
   calculation.
3. The provenance-specific agreement reports are available. The kappa target
   was not achieved, and the assisted comparison is not independent
   human-versus-judge ground truth.
4. Preserve full tool-return evidence in any future evaluation run if
   independent general hallucination scoring is required.

## Additional human repeat review - 2026-12-20

Eleven previously reviewed development runs were
re-annotated through human-selected categorical labels.

- Matched pairs: 11
- Unmatched pairs: 0
- Excluded pairs: 0
- Additional API requests: 0

| Dimension | Observed agreement | Cohen's kappa |
|---|---:|---:|
| Correctness | 90.91% | 0.00 |
| Hallucination | 45.45% | -0.2222 |
| Constraint adherence | 81.82% | 0.00 |
| Task success | 81.82% | 0.00 |

Mean observed agreement across dimensions: 75%.

The evaluation includes five original independent
human annotations and eleven additional human repeat
reviews covering distinct runs. Four remaining runs
have AI-assisted human-approved annotations.

The repeat reviews are not independent blind ground
truth. Original annotations and agreement reports
remain unchanged. Confidence and individual rationales
were not collected during the repeat review.

One constraint label was normalized from "violated"
to "violation" without changing its meaning.

The target kappa of 0.60 was not achieved.
Small sample size, class imbalance, limited evidence
and judge-human disagreement restrict interpretation.

Evidence:
- evidence/c9/annotations_human_repeat_review.csv
- evidence/c9/agreement_groq120b_human_repeat.json
