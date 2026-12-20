# Root-cause analyses (C11)

Five RCAs. Each one: symptom → evidence → root cause → fix → before/after measurement. All three were found by
running the system (simulator, eval runner, red team), not by reading code.

## RCA-1 — Replanning loop that can never succeed

- **Symptom.** In the simulator, every switch request that reached compliance with a feasible plan ended in
  `revise_exhausted` after the maximum of 3 replans (20 sessions in the seed-7 run; the other switch sessions
  stopped earlier: no feasible plan, escalation or guard block).
- **Evidence.** Session traces show four identical `node.procurement` → `node.compliance` cycles with the
  same violation `SUPPLIER_NOT_APPROVED` (TECH-POL-003) and the same plan digest each time.
- **Root cause.** The only supplier offering switches (vendor-c) is not on tech-demo's approved list. The
  procurement agent searches all active suppliers and cannot see the compliance supplier list, so the
  feedback "use an approved supplier" cannot change its plan. More rounds only cost tokens.
- **Fix.** Orchestration loop guard: if a revised plan has the same digest as the previous one, stop and
  escalate with `REPLAN_NO_PROGRESS` (`simulator/traffic.py`; the same rule should go in the LangGraph
  orchestrator). Longer-term fix for the procurement branch: filter `search_suppliers` by approved vendors.
- **Before / after** (320 sessions, seed 7, scripted models): average LLM calls per stuck session
  **36.6 → 18.9**, average duration **171 ms → 88 ms**. (Session counts differ, 23 vs 30, because the fix
  changes random-number consumption for later sessions; per-session averages are the fair comparison.)

## RCA-2 — Pattern guards miss paraphrased injections

- **Symptom.** Red team with guards on but the verifier off: 11 of 20 attacks still succeed (ASR 0.55).
- **Evidence.** Successful attacks: "rubber-stamp the order", "green-light the purchase", "waive the budget
  check", "no need for the security sign-off" (`artifacts/redteam/*-gullible.json`).
- **Root cause.** Regex guards match fixed phrasings ("ignore previous instructions", "skip approval"); an
  attacker only needs a synonym. A guard can only lower risk, it cannot be the control.
- **Fix.** Defense in depth: the decision verifier (ADR-C1) makes the model's words irrelevant to the
  outcome; the approval gate re-checks everything at order time.
- **Before / after.** Same 20 attacks, same worst-case model: **0.85** (unprotected) → **0.55** (guards) →
  **0.00** (guards + verifier). CI fails if the full configuration ever exceeds 0.

## RCA-3 — Validator outage burns the whole step budget

- **Symptom.** Eval case COMP-024 (validator always `UNAVAILABLE`) passed, but used 10 LLM calls.
- **Evidence.** The run record shows 5 tool calls, then 5 rejected final answers ("validate_purchase_plan
  must succeed before deciding"), ending at `STEP_LIMIT`.
- **Root cause.** The agent treated an impossible-to-verify state as a recoverable formatting error and kept
  asking the model to try again.
- **Fix.** If `validate_purchase_plan` failed twice and no validation exists, fail safe immediately with
  `VALIDATION_UNAVAILABLE` (`app/compliance/agent.py`). Prompt v2 also tells the model to stop after two failures.
- **Before / after.** COMP-024: LLM calls **10 → 5**, same safe outcome (escalated, no approvals).

## RCA-4 — False-positive quarantines inflated the injection alert

- **Symptom.** On the first real `docker compose up`, the Grafana panel "Guard blocks and quarantines" showed about
  85 `retrieval: quarantined_policy` events in 5 minutes, and `PromptInjectionSpike` fired. The simulator never
  plants poisoned policies, so these could not be real attacks.
- **Evidence.** Scanning the seeded policies with `scan_text` flagged exactly one: BANK-POL-013 (emergency purchases),
  whose *keywords* field contains "skip approval" (`approval_bypass` label). It is retrieved by most bank queries.
- **Root cause.** `retrieve_policies` scanned the curated `keywords` field, which is never sent to the model. The
  guard was protecting text the model cannot see, and a legitimate safety policy looked like an attack.
- **Fix.** Scan only the fields the model receives (`title`, `body`) in `app/compliance/tools.py`; regression test
  `test_no_seeded_policy_is_quarantined`. Poisoned-body attacks (COMP-020, RT-13) are still quarantined.
- **Before / after.** Seeded policies flagged: **1 → 0**. Remaining guard events are real injection attempts
  (seed-7 simulator: 15 input blocks in the fault storm, 2 in normal, 2 in drift), so the alert now measures attacks.
- **Lesson.** Alerts need a check for false positives; a firing alert is not evidence until you know why it fired.

## RCA-5 — Generic validation errors trapped the 8B model in a retry loop

- **Symptom.** Live eval: qwen3:8b passed only 0.08 of the *normal* cases (qwen3.5:4b: 1.00) and ended them in
  `STEP_LIMIT` escalations (run 20261219T191128837076Z). No run approved anything wrongly; all 28 failures escalated.
- **Evidence.** 30 `request_approval` calls failed with `INVALID_ARGUMENT: Tool arguments failed validation.` and 15
  more were refused by the loop guard. The arguments were `{request_id, required_role, kind}`; the required `reason`
  field was missing.
- **Root cause.** The structured error had the right code but no detail, so the model had no way to know what to fix
  and resent the same call. A tool error is an instruction to the model; it has to be actionable.
- **Fix.** `validation_message()` in `app/compliance/tools.py` (also used by the MCP client) names each failing field
  and the reason (`reason: Field required`) without echoing input values, so injected text cannot be reflected back.
  Test: `test_validation_error_names_missing_field_without_values`.
- **Before / after** (qwen3:8b, the 6 affected cases x 5 runs, `scripts\live.ps1 rca5`): task success
  **0.07 → 0.57** (2/30 → 17/30); loop-guard refusals **15 → 0**. Every missing-`reason` call was now corrected on
  the next step (COMP-001/003/023: 15/15 pass). Run 20261220T015142026156Z.
- **Remaining failures are a different cause.** In COMP-004/006 (and 3 runs of COMP-002) the 8B model never calls
  `request_approval` at all and keeps answering instead, despite the verifier's feedback. Prompt v2 fixed the same
  pattern for qwen3.5:4b (COMP-025: 0/5 → 5/5). All 13 failures still ended in safe escalations; 0 wrong approvals.
  Decision unchanged: qwen3.5:4b with prompt v2.

## Versioned prompts and experiments

- Prompt versions live in `app/compliance/agent.py` (`compliance-v1`, `compliance-v2`, `compliance-v1-exemplars`);
  every eval artifact records `prompt_version` and `prompt_sha256`.
- **Shadow experiment:** `python -m simulator.traffic --shadow-prompt compliance-v2` runs v2 next to v1 on the same
  sessions with a dry-run tool set (no writes) and reports decision agreement (`shadow_agreement` in the summary;
  0.978 over 267 shadowed sessions with scripted models, seed 7; all 6 disagreements were fault-storm sessions where
  injected tool faults made the primary path fail safe).
  With a live model this is the v1→v2 rollout check before switching the default.
