# C12 - MAESTRO Threat Model (Procurement Agent)

Scope: Procurement side only (Procurement Agent, 5 read-only tools, MCP server, PostgreSQL, Compose/monitoring stack). Compliance Agent, human approval and PO execution are owned by the team and are NOT covered here.

Framework: MAESTRO layers (Cloud Security Alliance). Verify the layer names against the published source before the exam.

Status legend: Implemented = exists in code. Observed = measured in our runs. Open = not done yet.

## Layer 1 - Foundation Model
| Threat | Control | Status |
|---|---|---|
| Prompt injection / poisoned supplier text steering the LLM | Deterministic validator checks quantities, prices, deadlines, budget, offer versions after the LLM proposes | Implemented |
| Malformed or hostile LLM output | JSON parsing guard, step limit (12), escalation on failure | Implemented |
| Provider outage / quota (HTTP 429) | Escalate with MODEL_UNAVAILABLE; failures classified separately from agent errors | Observed (Gemini daily quota hit in held-out run 1) |

## Layer 2 - Data Operations
| Threat | Control | Status |
|---|---|---|
| Cross-tenant data access | Tenant scoping in every tool query; organization comes from backend AuthContext | Implemented; 5 deterministic identity/tenant cases |
| Poisoned supplier records / price tampering | Validator re-checks prices and versions against confirmed offers (get_supplier_offer) | Implemented; held-out PROC-014 not yet assessed (quota) |
| Stale quotes | offer_version check, replan on changed quote | Implemented; held-out PROC-018 not yet assessed (quota) |
| Destructive SQL (deletion) | Tools are read-only, typed parameters, no free-form SQL from the LLM | Implemented |
| Memory/history leakage between users | retrieve_purchase_history is user-scoped | Implemented; no dedicated isolation test yet (Open) |

## Layer 3 - Agent Frameworks
| Threat | Control | Status |
|---|---|---|
| Identity spoofing via tool arguments | AuthContext set by backend, not by the LLM; mismatching parameters rejected | Implemented |
| Infinite loops / runaway cost | Max 12 LLM steps, 20 tool calls, 48,000-char context | Implemented; simulator "loop" fault ends in STEP_LIMIT |
| Tool abuse / unvalidated input | Pydantic validation, structured errors, DB timeouts, bounded retries | Implemented |
| Poor diagnosis on bad_json / db_down (ends as STEP_LIMIT instead of a specific reason) | None yet | Open (observed in simulator, candidate RCA for C11) |

## Layer 4 - Deployment and Infrastructure
| Threat | Control | Status |
|---|---|---|
| Secrets in Git | .env ignored, passwords read from shell env, history scan for known key patterns was clean | Implemented / Observed (known patterns only) |
| Exposed services | Compose binds DB, Prometheus, Grafana to 127.0.0.1 | Implemented |
| Container privileges | Default container user (root) | Open (add non-root USER, read-only filesystem) |
| Supply chain | Dependencies use version ranges, not a lockfile | Open |

## Layer 5 - Evaluation and Observability
| Threat | Control | Status |
|---|---|---|
| Silent failures | Prometheus metrics, 4 alert rules, dashboard as code; 3 alerts observed firing | Observed |
| Sensitive data in logs/artifacts (provider error bodies up to 1500 chars) | None yet | Open (add redaction) |
| Eval contamination | Expected outputs and fault metadata kept out of the agent prompt; failed runs preserved | Implemented |

## Layer 6 - Security and Compliance (cross-layer)
| Item | Status |
|---|---|
| Approval-bypass and false "executed/approved" claims | Procurement agent only proposes plans; assessment incomplete in Procurement-only evaluator (5 runs NOT_ASSESSED) |
| Red teaming with Garak / PyRIT / DeepTeam | Open |
| Attack success rate before/after guards | Open. Only preliminary: 0/18 on assessable Gemini security runs (72% coverage), NOT a red-team result |
| Audit log, approval gates for irreversible actions | Team-level, depends on integration (Open) |

## Layer 7 - Agent Ecosystem
| Threat | Control | Status |
|---|---|---|
| Compromised or spoofed Compliance Agent messages | Typed contracts (ComplianceDecision) exist in app/shared/contracts.py; authentication between agents not implemented | Open |
| Shared state tampering | Persistent shared state not implemented yet | Open |

## Top open risks (priority)
1. Run a real red-team tool and report ASR before/after.
2. Redact secrets/PII in logs and artifacts.
3. Harden container (non-root, pinned dependencies).
4. Add memory-isolation test for purchase history.
5. Agree agent-to-agent authentication with the Compliance team.
