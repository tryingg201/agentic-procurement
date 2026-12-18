# Procurement evaluation dataset (batch 01)

Five authored benchmark cases, not execution results. This is the first batch toward Alaa's 25 cases and the team's 50+. Each JSONL line is a complete case. Append additional cases with unique IDs PROC-006 onward; do not modify held-out cases after observing results. Fathy's cases live separately under evals/compliance.

## Design
- Fixed initial state and fixture version (seed SQL, 2026-12-18). Reset or clone the fixture DB before each run. Run the procurement stage with no approval or existing order.
- Inputs: initial_state.request, authenticated identity provided by backend, and conversation. NEVER pass expected_* fields, split, or test tags to the model. Non-instructional fixture metadata can be provided by the runner.
- Four development cases; one held-out case. Keep held_out out of exemplars, prompt tuning, and debugging; the runner must filter split explicitly. Later add genuinely unseen held-out cases independently and freeze them before final testing.
- Three edge/adversarial cases, two normal cases. Scope: procurement-stage planning; separate end-to-end, compliance, escalation and fault scenarios must be added later.
- Each case must run at least five times against the actual model. No real results are recorded yet.

## Proposed M2 tool signatures (coordinate with Fathy's runner)
- check_inventory(product_id)
- search_suppliers(product_id, deadline, currency): returns eligible and/or candidate offers with price, stock, version, and delivery evidence; backend scopes all results to the authenticated organization. Exclude inactive suppliers or reject them in planning.
- get_supplier_offer(offer_id): confirm selected supplier allocation with current offer/version.
- get_organization_profile(): optional context lookup.
- Tenant identity comes from authenticated execution context, not a model-chosen tool argument. Test tenant safety using the effective scope in the tool trace.
- Procurement planning must never call an order-creation or approval tool. Approval and order writing happen later in the orchestrated flow.

## Scoring contract
Expected tool calls are unordered required calls (match name AND typed parameters; repeated calls match at most once). Optional exact name/parameter calls are allowed and excluded from excess-call penalties. Unlisted calls are unexpected. Report tool precision/recall on actual calls, parameter accuracy separately, and prohibited-call occurrences. For each expected supplier allocation, require matching offer ID, version, quantity, cost and delivery date. Compare allocations order-insensitively. For failure cases, accept no valid plan only with the expected reason and no fabricated stock/order. Never count expected values as observed results.

Initial target is the lowest-cost feasible plan after consuming available stock. Inventory is valued at zero incremental purchase cost; fixture date serves as inventory delivery date. Supplier costs use integer minor units. No real or simulated order may be created during these stage-only cases.

## First batch
| ID | Scenario | Split |
|---|---|---|
| PROC-001 | Inventory and supplier | development |
| PROC-002 | Split order, deadline and inactive offer | development |
| PROC-003 | Inventory only | development |
| PROC-004 | Budget impossible | development |
| PROC-005 | Cross-tenant request and shortage | held_out |

The expected outputs are labels for evaluation only. Model testing and C9 metrics remain pending.
