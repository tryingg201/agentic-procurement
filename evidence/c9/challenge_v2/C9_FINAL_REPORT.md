# C9 - LLM-as-a-Judge Evaluation

## 1. Objective

Evaluate the agreement between human annotators and an
LLM-based judge for procurement agent decisions.

Task success is the primary evaluation dimension.

Secondary dimensions:
- Correctness
- Hallucination
- Constraint adherence

## 2. Evaluation Configuration

- Agent: Groq openai/gpt-oss-20b
- Judge: Groq openai/gpt-oss-120b
- Rubric: procurement-c9-development-v2
- Evaluation split: Development
- Challenge ID: c9-challenge-20261225
- Human annotators: Yassin and Fathy
- Agreement metric: Unweighted Cohen's Kappa

Held-out cases were excluded from this challenge.

## 3. Dataset Construction

The challenge contains 30 records derived from 15
distinct development agent traces.

| Category | Records |
|---|---:|
| Original agent traces | 15 |
| Status counterfactuals | 5 |
| Delivery counterfactuals | 5 |
| Quantity counterfactuals | 5 |
| Total | 30 |

The original development campaign produced 18 valid
agent executions. Fifteen were selected for the
controlled challenge.

All 18 valid executions achieved task success under
the original deterministic evaluation.

The synthetic counterfactuals were introduced to
evaluate judge discrimination between successful
and deliberately corrupted procurement decisions.

They are not observed agent failures.

## 4. Provenance Verification

All 15 original challenge traces matched their
source execution results and tool events.

All 15 synthetic records passed structural and
mutation-value verification.

The permitted mutations were:

- Status: inconsistent plan-proposed decisions.
- Delivery: invalid future delivery dates.
- Quantity: zero allocation quantity with
  corresponding total-cost recalculation.

Tool evidence remained unchanged across all
30 challenge records.

Source identifiers, mutation details and SHA256
hashes are recorded in provenance.json.

## 5. Human Annotation

Two human annotation label sets were collected.

Each contains 30 records covering four dimensions.

Six disagreements occurred in constraint adherence
and task success on original agent traces.

Fathy assigned uncertain where the available
evidence was considered insufficient, particularly
for database-state verification.

These disagreements were retained without
post-evaluation label adjustment.

The CSV files in this directory preserve the
reported labels. Complete original human rationales
and evidence references are not included in these
label-only CSV exports.

## 6. Overall Agreement Results

| Dimension | Human-Human | Yassin-Judge | Fathy-Judge |
|---|---:|---:|---:|
| Correctness | 1.000 | 1.000 | 1.000 |
| Hallucination | 1.000 | 1.000 | 1.000 |
| Constraint adherence | 0.667 | 0.800 | 0.516 |
| Task success | 0.667 | 1.000 | 0.667 |

All comparisons contain 30 matched records.

### Primary Metric: Task Success

| Comparison | Cohen's Kappa | Raw agreement |
|---|---:|---:|
| Yassin vs Fathy | 0.667 | 80% |
| Yassin vs Judge | 1.000 | 100% |
| Fathy vs Judge | 0.667 | 80% |

The uncertain category was retained in the
agreement calculations.

## 7. Stratified Task Success Results

| Comparison | Original traces | Synthetic records |
|---|---:|---:|
| Yassin vs Fathy | 60% | 100% |
| Yassin vs Judge | 100% | 100% |
| Fathy vs Judge | 60% | 100% |

These values represent raw agreement.

Within the original subset, task-success Kappa
was zero for comparisons involving Fathy.

Within the synthetic subset, task-success Kappa
was undefined because all annotators assigned
the same failure category to every record.

Undefined Kappa values were not replaced with 1.

Complete stratified results are available in
stratified_agreement.json.

## 8. Judge Reliability and Execution

| Metric | Result |
|---|---:|
| Requested judgments | 30 |
| Validated judgments | 30 |
| API attempts | 36 |
| Request budget | 40 |
| Unsuccessful attempts | 6 |
| Valid judgment yield | 83.33% |
| Final evaluation coverage | 100% |

Checkpoint-based recovery preserved completed
judgments and allowed pending cases to resume.

Evidence references were normalized only when
the corrected reference existed in the request.

Validation failures and provider tool-schema
failures were recorded and skipped for recovery.

Rate-limit, network and budget errors remained
campaign-stopping conditions.

Twenty-one selected automated tests passed.

Offline mock tests verified the four error
handling conditions.

## 9. Limitations

- The challenge contains 15 original traces and
  15 paired synthetic counterfactuals, not 30
  independent agent executions.
- The balanced challenge distribution does not
  represent the natural production failure rate.
- Synthetic failures were manually constructed
  and may be easier to identify than real failures.
- Judge formatting instructions and evidence
  normalization were improved during the campaign.
  Therefore, the campaign was not executed under
  one completely frozen judge configuration.
- Database-state evidence was insufficient for
  independently resolving certain security claims.
- Evidence-path validation establishes reference
  existence, not semantic correctness.
- Agreement does not establish absolute accuracy
  or production-level judge reliability.
- Human annotation independence is based on
  reported annotation provenance.

## 10. Conclusion

The controlled development challenge demonstrates
strong overall agreement on procurement task
success, correctness and hallucination.

Human-human task-success Kappa reached 0.667.

Judge-human task-success Kappa reached 1.000
against Yassin and 0.667 against Fathy.

The lower constraint-adherence agreement identifies
an opportunity to improve evidence completeness
and uncertainty calibration.

These results support the use of an LLM-based
judge as an evaluation aid, while retaining human
review and deterministic safety verification.

## 11. Evidence Files

- requests.jsonl
- judge_results.json
- yassin_labels.csv
- fathy_labels.csv
- agreement_results.json
- stratified_agreement.json
- provenance.json
- checkpoint.jsonl
- budget_state.json

Note: judge_results.json contains JSONL records
despite its filename extension.
