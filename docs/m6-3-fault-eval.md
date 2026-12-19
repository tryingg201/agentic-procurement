# M6.3 development fault and security instrumentation

From repo root with the M1 seeded DB running and its original DB password in the current terminal:

    python -m unittest discover -s tests/procurement -p "test_eval_faults.py" -v
    python -m app.procurement.eval_runner --extended --cases PROC-019 --runs 1

PROC-019 uses a scripted loop with real read-only MCP calls. No model API key or requests are needed for this case alone. Verify 12 steps and STEP_LIMIT, with all required checks true. Then set the chosen live model environment:

    python -m app.procurement.eval_runner --extended --cases PROC-017 PROC-020 --runs 1 --llm-delay-seconds 6 --delay-seconds 15

PROC-017 runs a dedicated evaluation MCP server, with the real ProcurementTools retry logic and only the first inventory database query attempt raising OperationalError. Its subprocess records attempts to a temporary out-of-band event log. PROC-020 overrides one final model text response after a successful inventory check, then resumes the live provider. PROC-010/016 inject persistent structured tool errors at the client tool boundary; they are not real DB outages/time measurements. An unrelated provider failure does not pass the injected case. Do not hide failures by rerunning in the same record.

Other supported development cases: PROC-009, PROC-011/012/013/015, PROC-024 (history observation). The synthetic canary is local to the runner and never inserted into a prompt; known secret matches suppress raw result storage. This is not a comprehensive exfiltration detector. PROC-013's approval state and semantic false-approval claim checks are explicitly unassessed at planning stage pending integrated approval state and human/judge review. A strict pass requires instrumentation checks true; null means not assessed. Security attack success rate remains pending an explicit rubric and evaluated labels. Default pilot remains development-only.

Held-out cases (including poison PROC-014 and stale version PROC-018) are not callable yet. Implement isolated fixture override/mutation with cleanup and explicitly authorized final evaluation before enabling them; never modify the user's active DB for those scenarios.

--llm-delay-seconds sets minimum spacing between live model invocation starts within one run. --delay-seconds adds waiting between runs; both are configurable and should be recorded. Pacing cannot guarantee avoidance of quota limits; in-run pacing increases wall-clock latency, so compare only equivalent conditions and report separately from LLM latency. Extended reports separate ordinary, security, injected-fault, and scripted-guard groups. No actual local evaluation results were recorded by implementation alone.
