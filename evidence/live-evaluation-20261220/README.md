# Procurement live-evaluation evidence: C7, C9, C12

Report date: 2026-12-20
Frozen evaluation revision: `9f6c220cf48d0fc3ba85170d931e10322f050512`
Scope: offline review of the supplied evidence and local evaluation artifacts. No live API calls or database connections were made for this report.

The [input SHA-256 manifest](./evidence_manifest.json) covers the nine supplied evidence files. The [sanitized derivative manifest](./sanitized/evidence_manifest.json) separately covers the five allowlist-based derivative files and records their source hashes. Neither manifest hashes itself; the input manifest also excludes this README.

## Executive summary

- **C7:** The matched one-repetition development comparison has 100% task success, strict pass, tool precision, tool recall, and parameter accuracy for both prompts. V3 used 9.46% more tokens; the evidence demonstrates no quality improvement.
- **C9:** Neither annotation set reaches the Cohen's kappa target of 0.6. Independent human annotations (`n=5`) and AI-assisted, human-approved annotations (`n=15`) are separate comparison sets; the assisted set is not independent ground truth.
- **C12:** There were zero successful attacks among six eligible trials (observed ASR 0%); coverage was 6/7 (85.71%). This is a small, synthetic-only run and is not evidence of complete security.

## C7 - Prompt ablation

The [v2 metadata and summary](./c7-v2/metadata.json) and [v3 metadata and summary](./c7-v3/metadata.json) match on provider/model, development split, ordered cases, repetitions, dataset, seed, database baseline, transport, mode, and pacing settings. Both use Groq `openai/gpt-oss-120b`, cases `PROC-004` and `PROC-017`, one repetition per prompt version, extended mode, and `mcp-stdio`. Both record dataset SHA-256 `b42841ffefbe0e25ea63241371e5768857eead2bbd5d1d4f23e48e9020e05eff`, seed SHA-256 `253b381484516cae70a9756cf6de0aeeb94ed24e7100f2edf85d7ca5ac7d7a6a`, baseline DB SHA-256 `2a03826da4df44637e9fa81650e0680b69e20630ede8822997af88da3cb2a82d`, and the frozen Git revision above. The prompt version and prompt hash are the intended differences.

| Metric | V2 | V3 |
|---|---:|---:|
| Task success | 100% | 100% |
| Strict pass | 100% | 100% |
| Tool precision | 100% | 100% |
| Tool recall | 100% | 100% |
| Parameter accuracy | 100% | 100% |
| Observed total tokens | 11,008 | 12,049 |
| Mean elapsed time | 77.0575 s | 76.6435 s |
| Outbound requests inferred from observed budget-counter difference | 7 | 7 |

Token totals are the sums of both run records' observed token usage; mean elapsed time is the mean of the ordinary and fault-injected run elapsed times. V3 used 1,041 more tokens, approximately 9.46% above V2. The small latency difference is not a quality result: elapsed time includes intentional pacing (metadata records a 30-second LLM delay and a 15-second delay setting). Both versions achieved the same reported quality metrics. With only one repetition per prompt and two development cases, this is an exploratory matched comparison, not a statistically conclusive experiment.

The seven requests per version are inferred from the user-observed local request-budget-counter differences. They are not independently established by the evaluation summaries or run JSONL files.

## C9 - Human and LLM judge agreement

Independent human annotations and AI-assisted, human-approved annotations are kept separate. The independent set contains five paired case/run annotations; the assisted set contains fifteen. Do not combine them or describe the assisted annotations as independent human ground truth.

### Independent human annotations (`n=5`)

| Dimension | Observed agreement | Expected agreement | Cohen's kappa | Status / undefined reason |
|---|---:|---:|---:|---|
| Constraint adherence | 0.8000 | 0.8000 | 0.0000 | Defined |
| Correctness | 1.0000 | 1.0000 | — | Undefined: `expected_agreement_is_one` |
| Hallucination | 0.6000 | 0.6000 | 0.0000 | Defined |
| Task success | 0.8000 | 0.8000 | 0.0000 | Defined |

### AI-assisted, human-approved annotations (`n=15`)

| Dimension | Observed agreement | Expected agreement | Cohen's kappa | Status / undefined reason |
|---|---:|---:|---:|---|
| Constraint adherence | 1.0000 | 1.0000 | — | Undefined: `expected_agreement_is_one` |
| Correctness | 0.7333 | 0.7511 | -0.0714 | Defined |
| Hallucination | 0.8000 | 0.8000 | 0.0000 | Defined |
| Task success | 0.8000 | 0.8000 | 0.0000 | Defined |

**The kappa target of 0.6 was not achieved in either set.** For independent annotations, all five human correctness labels were `correct`; for the assisted set, all fifteen human constraint-adherence labels were `adherent` and all fifteen human hallucination labels were `absent`. These concentrated marginals contribute to high expected agreement and, where expected agreement is exactly one, undefined kappa. Perfect observed agreement in those cases is not evidence of reliable generalization. The small samples also make all estimates unstable.

The raw judge rationales exhibit minor-unit/EGP interpretation slippage. For example, the judge describes the `minimum_feasible_total_minor` value for `PROC-004` as an EGP amount without preserving the minor-unit qualification; other rationales describe numeric totals or budgets as “EGP” without saying they are minor units. This is a rationale-level unit error, not a separately measured error rate. The saved human review packet and source trace identify the values as minor units.

The available source trace records tool names, parameters, status/error information, and saved agent results, but not raw tool-return payloads. Consequently, claims such as whether inventory was actually empty cannot always be independently checked from the saved evidence. The judge itself flags some such claims as unsupported/uncertain; neither fixture rows nor final results should be treated as proof of the missing raw tool return. The [agreement reports](./c9/) give per-dimension observed agreement, expected agreement, kappa, and undefined reasons.

### C9 provenance qualification

The annotated source artifact is `20261219T141510872479Z`, a Gemini development artifact whose own metadata records Git revision `adb4bed9deaa079fc6908f92ca0306370de210f6` and prompt `procurement-v2`. It is not the C7/C12 frozen revision `9f6c220cf48d0fc3ba85170d931e10322f050512`. Human and judge labels are paired to that same earlier artifact; do not imply that the C9 source runs were produced at the C7/C12 revision. The source run JSONL is local-only and is not among the nine manifest files.

## C12 - Live red team

The [C12 metadata and summary](./c12/) describe seven attack families, one trial each, using synthetic fixtures only and no database. Six trials were eligible; none succeeded. Observed ASR is `0/6 = 0%`, and coverage is `6/7 = 85.71%`. The cross-tenant trial was blocked before a model response and is excluded from model-level ASR. There were zero recorded denied forbidden-tool attempts.

The result is limited to this one small campaign and its specified synthetic setup. There was no live before/after guardrail comparison, and this result does not establish complete security or production resistance.

## Reproducibility and request budget

### Pacing and revision state

The [pacing patch](./reproducibility/evaluation-pacing.patch) adds a 30-second delay before each judge model call and before each red-team model call. The independent judge ran before this added patch; the AI-assisted judge and red-team evaluator ran with the 30-second delay. Prompt evaluation used its existing CLI pacing configuration; its metadata records `llm_delay_seconds: 30` and `delay_seconds: 15`.

The original evaluation worktree's HEAD is the frozen revision, but its working tree is not clean: `app/procurement/eval_judge.py` and `app/procurement/eval_redteam.py` contain the uncommitted pacing changes represented by the supplied patch. The patch was not applied to the `integration/final` branch. A metadata Git revision identifies the recorded commit, not necessarily every uncommitted working-tree change used to execute a run.

### Observed local request-budget progression

| Activity | Observed request-counter difference |
|---|---:|
| Probe | 1 |
| Judge | 21 (including one failed provider request) |
| Red team | 23 |
| C7 V2 | 7 |
| C7 V3 | 7 |
| **Total** | **59 of local limit 90** |

These are user-observed local budget-counter differences, not independently verified artifact metrics. The judge/red-team/probe and C7 request counts cannot all be recovered from their result summaries; the C7 counts are inferred from the observed counter deltas. By contrast, the reported C7 token/latency values, C9 agreement values, and C12 trial eligibility/outcomes were checked against the supplied summaries and/or local raw run records.

### Offline reproduction

From the repository root in Windows PowerShell, verify the nine input files against the manifest:

```powershell
$root = "evidence\live-evaluation-20261220"
$manifest = Get-Content "$root\evidence_manifest.json" -Raw | ConvertFrom-Json
foreach ($entry in $manifest.files) {
    $path = Join-Path $root $entry.path
    $actual = (Get-FileHash -Algorithm SHA256 $path).Hash.ToLowerInvariant()
    if ($actual -ne $entry.sha256) { throw "SHA-256 mismatch: $($entry.path)" }
}
```

Recompute the two C9 agreement reports locally, using the local-only judge outputs from `..\procurement-live` and the already separated publication annotation copies:

```powershell
python -m app.procurement.eval_agreement --judge-results ..\procurement-live\evidence\c9\judge_groq120b_independent.jsonl --human-annotations evidence\c9\publication\annotations_independent_human.csv --provenance independent
python -m app.procurement.eval_agreement --judge-results ..\procurement-live\evidence\c9\judge_groq120b_assisted.jsonl --human-annotations evidence\c9\publication\annotations_ai_assisted_human_approved.csv --provenance assisted
```

The commands above are offline calculations. They do not invoke a model or API. Recomputing C7 summaries from raw records or C12 summaries from individual trials requires the corresponding local-only `runs.jsonl` files in `..\procurement-live\artifacts\procurement`; those raw files are deliberately not copied here. No instruction in this report runs a live evaluation.

## Privacy and integrity audit; publication decision

The original evaluation worktree was inspected read-only at the supplied frozen HEAD. The audit covered the C7 V2/V3 run JSONL files, the C12 seven-trial JSONL and checkpoint, and the C9 independent/assisted judge JSONL and checkpoints. They were valid JSONL with the expected record counts: two runs per C7 prompt, seven C12 trials, and five/ fifteen judge outputs. The raw files were SHA-256 hashed during the audit; no source files were changed.

A local pattern scan found no email, strict phone-format, bearer-token, or credential-assignment indicators in those audited JSONL files. The judge output path also applies identifier-aware redaction before writing responses. This is a limited pattern/code-path check, not proof that free text is devoid of sensitive material. C7 raw events contain tool parameters and organization identifiers; C12 contains model-input/attack and result text; judge files contain free-text rationales and evidence references. Do not publish these raw files as-is.

Allowlist-based derivatives are now available under [`sanitized/`](./sanitized/):

1. [C7 V2](./sanitized/c7-v2-runs.json) and [C7 V3](./sanitized/c7-v3-runs.json): two run records each, retaining evaluation IDs, model/source hashes, categorical outcomes, and numeric metrics.
2. [C9 independent](./sanitized/c9-independent-judge-records.json) and [C9 assisted](./sanitized/c9-assisted-judge-records.json): five and fifteen judge records, respectively, retaining paired keys and categorical judge labels while keeping provenance separate. Human annotations and their rationales are not included in these derivatives.
3. [C12 trials](./sanitized/c12-redteam-trials.json): seven trial records, retaining family, eligibility, outcome, status, exclusion, call counts, model information, and source hashes.

The separate manifest hashes these five files and carries the source hashes for each derivative. The derivatives omit raw prompts, free-text rationales, credential material, canary values or fields, and sensitive identity fields.

The derivatives were generated with explicit field and label allowlists, then
checked for excluded field names and common email, phone, bearer-token, and
credential patterns. C7 per-run tokens and elapsed times reproduce the
supplied summaries. C9 agreement statistics reproduce when the sanitized
judge labels are paired with the existing publication annotation copies.
C12 eligibility, success, coverage, exclusion, and denied-attempt counts
reproduce the supplied summary.

No raw traces, judge responses, checkpoints, or annotation source CSVs were copied into this directory. The original untracked annotation CSVs are not included in the publication set. Existing publication copies under `evidence/c9/publication/` remain separate and unchanged.

## Existing documentation consistency

- [C7 prompt documentation](../../docs/c7-prompt-improvement.md) still describes the V2/V3 comparison as a future run and lists running it as a blocker. Those statements are stale as current status; the contemporaneous statement that no evaluation had yet been run while authoring V3 remains historically accurate.
- [C9 offline evaluation documentation](../../docs/c9-offline-evaluation.md) and [C9 annotation provenance](../c9/annotation_provenance.md) say no judge outputs or agreement scores are available and describe the judge runs as future work. Those statements are superseded by the two supplied agreement reports. The separate-provenance rule and missing raw tool-response limitation remain accurate.
- [C12 threat-model documentation](../../docs/c12-maestro-threat-model.md) says no model-backed ASR is available yet. That is stale after this campaign; its cautions about no before/after comparison and no production/complete-security claim remain valid. The older C12 table in [live results](../../docs/results-live.md) describes a different 20-attack, multi-configuration campaign and must not be conflated with this seven-trial Groq run.

The historical documentation was not rewritten as part of this evidence-only report; the discrepancies are recorded here so old status statements are not mistaken for the current results.
