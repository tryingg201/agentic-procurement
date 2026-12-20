# C9 annotation provenance

## Files and counts

- `annotations_independent_human.csv`: 5 rows supplied under the user's "Independent human annotations" section. These are stored separately and use `annotator_id=human_independent`.
- `annotations_ai_assisted_human_approved.csv`: 15 rows supplied under the user's "AI-assisted annotations approved by the human reviewer" section. These use `annotator_id=human_approved_ai_assisted`; they are not independent human ground truth and are not combined with the independent set.
- Both files use the requested label-column order first, followed by `evidence_refs`, `artifact_run_id`, and `annotator_id` from the existing template workflow. The existing template and legacy `artifacts/procurement/human_labels.csv` were not edited.

The annotator IDs above identify provenance categories, not personal identities. The labels and rationales were transcribed from the user's message without editorial changes. The AI-assisted classifications are recorded as user-described and human-approved; this task did not call a model or API and does not establish how the original assistance was produced.

## Evidence references and limits

Each row references the corresponding development request, saved run result fields/tool-call entries, and relevant seeded inventory/offer rows where present. The reference targets are actual records in `evals/procurement/cases.jsonl`, the Gemini development `runs.jsonl`, and `data/procurement/002_seed.sql`.

The run artifact contains tool-call names, parameters, success/error status, and the final structured result, but not raw tool-return payloads. Seed rows are fixture context; they must not be represented as proof that a tool returned those exact values during the run. This limitation was disclosed in the human review packet and should be retained when interpreting the annotations. No held-out cases were used.

## Agreement status

No judge-result file was available for pairing, so no Cohen's kappa or other agreement score was calculated. When actual judge labels become available, report the independent-human-versus-judge comparison separately using only its 5 paired run keys, with the small sample size clearly stated. Keep the 15 AI-assisted/human-approved rows separate; do not treat them as independent human ground truth. Use `app.procurement.eval_agreement` only after genuine paired judge labels exist.
