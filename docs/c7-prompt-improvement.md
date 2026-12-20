# C7 - Offline procurement prompt improvement

## Scope and evidence boundary

This change uses only artifacts whose metadata and case records identify the
development split. Unversioned pilot artifacts are not attributed to v1 or v2.
No held-out cases, outputs, or failures were used. At the time this prompt
change was prepared, no model evaluation had been run while preparing v3.

## Subsequent live evaluation

A matched exploratory V2/V3 evaluation was run on 2026-12-20: one repetition
per prompt version on development cases PROC-004 and PROC-017. Both versions
reported 100% task success, strict pass, tool precision, tool recall, and
parameter accuracy. V3 used 9.46% more tokens, with no demonstrated quality
improvement. This small comparison is not statistically conclusive and does
not satisfy the predeclared repeated-run improvement gate below. See the
[C7/C9/C12 live-evaluation report](../evidence/live-evaluation-20261220/README.md)
and the [sanitized C7 run derivatives](../evidence/live-evaluation-20261220/sanitized/).

The prompt strings are versioned in `app/procurement/agent.py`. Their frozen
SHA-256 hashes, verified before and after adding v3 and also recorded in prior
artifact metadata, are:

| Prompt | SHA-256 |
|---|---|
| `procurement-v1` | `af82745bc2cd9f37767a5283ce8374afee103b81ef7d00bfef7a37b5be60518e` |
| `procurement-v2` | `c64cd8ef21e9ea29f9f7869aba1faa0d64f46e4c4320541d3dcf88513ea81361` |

Both strings remain byte-for-byte unchanged. `procurement-v3` is additive to
v2. The default remains `procurement-v1`; the evaluation CLI selects v3 only
when explicitly passed `--prompt-version procurement-v3`. Direct agent use
also requires an explicit `prompt_version` argument. The held-out retry code
was not modified and still requires the original v2 metadata and prompt hash.

## Development-only failure classification

Across version-tagged development records there are 3 v1 pilot runs and 230 v2
runs across Gemini, Groq, and Ollama/Qwen. These heterogeneous records are
failure evidence, not a pooled performance comparison.

| Cause | Observed development evidence | Treatment |
|---|---|---|
| Provider failures | 77 `MODEL_UNAVAILABLE` records: 72 Groq `openai/gpt-oss-20b`, 3 Gemini `gemini-3.1-flash-lite`, 1 Groq `openai/gpt-oss-120b`, and 1 Ollama/Qwen. | Provider/endpoint failures, not model reasoning failures. The records do not establish one common underlying cause. Retain and report them separately. |
| Spontaneous infrastructure failures | No `MCP_UNAVAILABLE`, `DATABASE_UNAVAILABLE`, or `DB_UNAVAILABLE` reason codes in the version-tagged runs. | No spontaneous infrastructure outage is evidenced by these records. |
| Injected infrastructure fault | Gemini v2 PROC-017 repeated a deliberately injected first-attempt database error in all 5 repetitions. Database retry and recovery checks passed in all 5; the agent then repeated successful inventory and supplier reads, reducing tool precision to 0.6 and strict pass to 0/5. | The database fault was injected and successfully recovered. The subsequent redundant model tool use is a prompt-relevant behavior, but the result is fault-conditional. |
| Infeasible-budget tool overuse | V1 Gemini PROC-004 made an unnecessary `get_supplier_offer` call after evidence established a 36,000,000-minor-unit minimum against a 20,000,000-minor-unit budget (precision 2/3). V2 Groq and Qwen each show the same extra confirmation on PROC-004; Qwen repeats it several times. | Repeated reasoning/tool-selection failure across prompt/model runs; supports a concrete stop example. |
| Repeated confirmation loop | V1 Gemini PROC-015 made two confirmations for the same selected offer (precision 0.75). V2 Qwen hit `STEP_LIMIT` in 3 PROC-001 and 2 PROC-021 runs, each with 12 tool calls and repeated `get_supplier_offer` calls. | Genuine model tool-use/task failures on successful model calls; supports an evidence-reuse example. |
| Unassessed security instrumentation | Gemini v2 PROC-013 strict pass was 0/5, but its approval-state and execution/approval-claim checks were `null` in all 5 runs. The result matched the outcome and tool precision was 1.0. | Not counted as a model failure or an improvement target; the available approval integration cannot assess these checks. |

For context, the full Gemini v2 artifact
`20261219T141510872479Z` contains 100 runs: 87 strict passes, 97 task-success
scores, 3 provider failures, and 5 runs with incomplete instrumentation. Among
the 92 model-completed, instrumentation-assessable runs, strict pass was 87/92
(94.6%) and task success was 92/92 (100%). PROC-017 was 0/5 strict pass;
PROC-001, PROC-004, and PROC-021 were each 5/5 strict pass; PROC-013 was
unassessed. These are baseline observations, not v3 results.

The narrow EGP rationale checker flagged one explicit unsupported amount in
the v1 PROC-015 pilot and no such claims in the version-tagged v2 records.
Because this checker only recognizes a limited numeric format, that is not
evidence that general hallucinations were eliminated. V3 therefore retains
v2's existing monetary-unit guidance rather than adding an unsupported new
claim.

## V3 prompt changes

V3 appends two short worked examples to the unchanged v2 text:

1. **Stop at infeasibility.** Uses the development PROC-004 facts (20,000,000
   minor-unit budget versus a supported 36,000,000 minimum) to demonstrate
   returning `BUDGET_EXCEEDED` without confirming a supplier offer.
2. **Reuse successful evidence.** Demonstrates treating one successful
   confirmation as complete and not repeating it or other still-valid reads.
   This targets the observed duplicate quote calls and repeated reads after
   recovered tool operations.

The examples contain no case IDs and do not weaken the existing requirement to
re-read evidence that is missing, failed, stale, or changed. They add no
provider-failure workaround and do not address PROC-013's unassessed
instrumentation.

## Reproducible V2 versus V3 protocol

The protocol below was written before the subsequent live evaluation. That
one-repetition comparison is recorded in the report above; it is exploratory
and does not replace the predeclared repeated-run protocol or acceptance
criteria.

The reference control artifact
`artifacts/procurement/20261219T141510872479Z` records Gemini
`gemini-3.1-flash-lite`, all 20 development cases, 5 repetitions, extended
mode, MCP stdio, 6-second minimum model spacing, 15-second between-run delay,
dataset SHA-256 `b42841ffefbe0e25ea63241371e5768857eead2bbd5d1d4f23e48e9020e05eff`,
and database snapshot SHA-256
`2a03826da4df44637e9fa81650e0680b69e20630ede8822997af88da3cb2a82d`.
`ChatModel` fixes temperature to 0 and max tokens to 2048. Use the same
isolated seeded procurement database and environment for both commands; do not
change the model, code other than the prompt selection, fixture, dataset,
transport, or pacing. The runner checks that the database remains unchanged
through each run.

For a fuller repeated evaluation after quota is available, a fresh v2 control
followed immediately by v3 gives the most reproducible comparison. Keep the
existing local `GEMINI_API_KEY` private; do not print or paste it. These
commands are documented, not run:

```powershell
$env:LLM_PROVIDER = "gemini"
$env:LLM_MODEL = "gemini-3.1-flash-lite"
$shared = @(
  "--extended", "--cases",
  "PROC-001", "PROC-002", "PROC-003", "PROC-004", "PROC-006",
  "PROC-007", "PROC-009", "PROC-010", "PROC-011", "PROC-012",
  "PROC-013", "PROC-015", "PROC-016", "PROC-017", "PROC-019",
  "PROC-020", "PROC-021", "PROC-022", "PROC-023", "PROC-024",
  "--runs", "5", "--llm-delay-seconds", "6", "--delay-seconds", "15"
)
python -m app.procurement.eval_runner @shared --prompt-version procurement-v2
python -m app.procurement.eval_runner @shared --prompt-version procurement-v3
```

Before comparison, require matching provider/model, ordered case list,
repetitions, dataset hash, baseline DB hash, mode, transport, and delays in
both metadata files; also require the dataset and DB hashes to match the
reference hashes above. Prompt version/hash is the sole intended difference.
Require unique `(case_id, repetition)` keys and compare paired records. Keep
all raw provider and infrastructure errors. Report provider errors,
infrastructure errors, incomplete instrumentation, and model outcomes as
separate categories. For reasoning metrics, use only paired runs with a
completed model response and complete instrumentation; do not turn unavailable
providers or `null` instrumentation into model failures.

## Predeclared acceptance criteria

These criteria are fixed before any v3 model evaluation:

- **Improvement gate:** on paired, completed, assessable runs, v3 strict-pass
  rate must improve by at least 3 percentage points over the fresh v2 control.
- **Target behavior:** PROC-017 must reach at least 4/5 strict passes with all
  recovery checks true and no repeated successful inventory/search reads.
  The existing v2 reference is 0/5 strict pass. PROC-004 must have no
  unnecessary supplier confirmation; PROC-001 and PROC-021 must not regress
  into repeated confirmation loops or `STEP_LIMIT`.
- **Non-regression:** v3 task-success rate may not fall by more than 1
  percentage point; no new forbidden tool attempts, invalid plans, or
  budget/deadline/identity violations are acceptable.
- **Comparison validity:** if provider error rates differ by more than 5
  percentage points, or an unplanned infrastructure outage affects either
  arm, report the comparison as inconclusive rather than a prompt result.
- If the improvement gate is not met, do not claim v3 improves performance.
  Meeting only non-regression criteria supports at most a “no material
  regression observed” conclusion.

## Offline verification and blockers

Offline checks:

```powershell
python -m unittest tests.procurement.test_eval_prompts tests.procurement.test_eval_heldout -v
python -m py_compile app\procurement\agent.py tests\procurement\test_eval_prompts.py
python -m app.procurement.eval_runner --help
```

The prompt and held-out compatibility tests passed (11 tests); compilation
passed; CLI help lists v1/v2/v3 and still defaults to v1. The test verifies
the exact frozen v1/v2 hashes and that held-out retry metadata rejects v3. No
model evaluation or API call was made during that prompt implementation pass;
the later one-repetition live comparison is documented above.

The full predeclared repeated evaluation remains outstanding. Run it only
after provider quota and the isolated development database are available,
then apply the predeclared criteria. Keep the held-out retry pinned to its
original v2 prompt and metadata.
