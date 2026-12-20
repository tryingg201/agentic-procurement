# C9 - Human vs LLM Judge Evaluation

## Objective

Evaluate the reliability of an automated LLM judge
by comparing its judgments with human annotations
across four procurement evaluation dimensions.

## Methodology

- Human-annotated cases: 20.
- Human labels: 80.
- Judge: Groq openai/gpt-oss-120b.
- Rubric: procurement-c9-development-v2.
- Matching keys: artifact run ID, case ID, repetition.
- Metrics: exact agreement and Cohen's Kappa.
- Only matched human and judge results were included.

## Results

15 of 20 human-annotated cases had matching judge
results, representing 75% evaluation coverage.

| Dimension | Cases | Agreement | Cohen's Kappa |
|---|---:|---:|---:|
| Correctness | 15 | 100% | 1.0000 |
| Hallucination | 15 | 40% | 0.0000 |
| Constraint adherence | 15 | 60% | 0.0000 |
| Task success | 15 | 40% | 0.1234 |

Overall exact label agreement: 60% (36/60).

## Interpretation

Correctness achieved perfect observed agreement
within the matched sample.

Hallucination and constraint adherence achieved
no agreement beyond chance as measured by Kappa.

Task success showed limited agreement beyond chance.

These findings indicate that the automated judge
should not replace human review across all dimensions.

## Failure Analysis

The expanded judge campaign encountered invalid
evidence references in model-generated judgments.

An observed example was trace.events[9], which
referred to a nonexistent event in the request.

Strict evidence validation rejected this response.

Validation was not weakened to force completion.

## Limitations

- Evaluation coverage was 75%, not 100%.
- Five human-annotated cases lacked matched judgments.
- Missing cases were excluded rather than imputed.
- Incomplete coverage may introduce selection bias.
- The matched sample is small.
- Some traces lacked underlying tool response payloads.
- Independence and provenance should be considered
  when interpreting the combined results.

Missing cases:
PROC-017, PROC-021, PROC-022, PROC-023, PROC-024.

## Conclusion

The evaluation demonstrates the usefulness and
limitations of LLM-based procurement assessment.

Human oversight remains necessary, particularly
for hallucination detection, constraint adherence,
and task success evaluation.

The C9 evaluation is reported as partial and does
not claim full completion of the 20-case campaign.
