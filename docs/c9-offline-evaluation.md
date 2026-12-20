# C9 offline evaluation workflow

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
and kappa. Kappa is `null` when no pairs exist or expected agreement is 1.
`uncertain` is a valid category, not a missing value.

After merging annotator rows into one CSV with the template headers and distinct
`annotator_id` values, run:

```powershell
python -m app.procurement.eval_agreement evals\procurement\paired_annotations.csv --annotator-a human_1 --annotator-b judge_v1
```

There are no paired human-versus-judge labels yet, so no agreement result is
available. Five independent human labels and fifteen AI-assisted,
human-approved labels exist, but the latter are not eligible as independent
human ground truth.

## Judge interface and local preparation

`app.procurement.eval_judge` defines the development-only request format,
response schema, `JudgeAdapter` protocol, and response validation. The request
includes the case expectation and saved result/trace but excludes precomputed
evaluation scores to avoid circular scoring. Sensitive identifiers and
contact information are redacted before adapter use and before response
export; therefore, judges must use `uncertain` for identity checks that depend
on the exact masked values. It rejects held-out and unknown cases. The
prepare-only CLI writes local JSONL and does not instantiate a model, read
provider credentials, or call a network service:

```powershell
python -m app.procurement.eval_judge --artifact artifacts\procurement\20261219T141510872479Z --output evidence\c9\judge_requests_dev.jsonl
```

The included judge adapter interface can be exercised with a deterministic
offline adapter in tests. No provider-backed judge adapter has been selected or
implemented. After selecting and implementing one, this is the exact scoring
command shape (the adapter module must be provided first):

```powershell
python -m app.procurement.eval_judge --requests evidence\c9\judge_requests_dev.jsonl --adapter app.procurement.provider_judge:build_adapter --output evidence\c9\judge_results_dev.jsonl
```

The runner rechecks development-only keys, validates every response, and
refuses to overwrite an existing output file. The command above is intentionally
not run in this offline task; no model-backed judge result is claimed. Merge
validated judge rows with the human annotations under a distinct `annotator_id`
before running the kappa command.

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
python -m unittest tests.procurement.test_eval_agreement tests.procurement.test_eval_judge tests.procurement.test_eval_fuzz tests.procurement.test_eval_metrics tests.procurement.test_privacy
python -m py_compile app\procurement\eval_agreement.py app\procurement\eval_judge.py app\procurement\eval_rubric.py app\procurement\eval_metrics.py app\procurement\privacy.py
```

Verified in this implementation pass: all 35 focused C9 and privacy regression tests passed,
Python compilation succeeded, and the prepare-only CLI wrote and re-read 100
unique requests across the 20 development cases in a temporary directory.
No database fixture was changed and no real model/API was called.

Remaining human/model tasks:

1. Independent annotation is incomplete: only five of the 20 selected outputs
   currently have independent human labels. A second annotator must label the
   selected outputs independently before human-human agreement can be
   calculated. Keep the 15 AI-assisted, human-approved rows separate.
2. Select and configure a provider-backed judge adapter, then evaluate the
   prepared development-only requests. This change intentionally includes no
   provider adapter or API call.
3. Merge actual judge labels with independent human annotations only for
   matching case/repetition keys; initially there are five such human rows.
   Run the agreement command above and report per-dimension sample sizes.
   No human-versus-judge pairs or kappa are available yet.
4. Preserve full tool-return evidence in any future evaluation run if
   independent general hallucination scoring is required.
