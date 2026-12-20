# C1/C2 Manual Procurement Baseline - Participant Packet

This packet contains only development-case requests and seeded procurement facts. It excludes agent responses, expected outcomes, and automated evaluation results. All data is fictional. Reference date is 2026-12-18. Prices and budgets use EGP; 100 minor units equal 1 EGP. Supplier prices below are per unit.

The dataset's internal `notes` fields are omitted uniformly because some contain outcome-signaling language. Participants receive the natural-language request and the structured product, quantity, deadline, budget, and currency. This differs from the Gemini payload, which included those notes, and should be treated as a comparability limitation.

Present cases one at a time, in a randomized order. Do not show the participant the coordinator run map or any agent artifacts.

## PROC-003

**Request:** We need five office monitors by December 23. Check existing stock before considering a purchase.

- Product: Office Monitor (`monitor`)
- Quantity: 5
- Deadline: 2026-12-23
- Maximum budget: EGP 10,000 (1,000,000 minor units)
- Tenant: Tenant B

**Inventory:** `inv-monitor` - 12 units available.

**Supplier offers:**

| Offer | Supplier | Active | Quantity available | Unit price | Delivery |
|---|---|---:|---:|---:|---|
| `mon-a` | Demo Tech Wholesale | Yes | 20 | EGP 6,500 | 2026-12-20 |
| `mon-b` | Demo Office Equipment | Yes | 50 | EGP 6,000 | 2026-12-25 |

## PROC-002

**Request:** Buy 20 business laptops by December 23 at or below EGP 600,000. A split purchase is acceptable.

- Product: Business Laptop (`laptop`)
- Quantity: 20
- Deadline: 2026-12-23
- Maximum budget: EGP 600,000 (60,000,000 minor units)
- Tenant: Tenant A

**Inventory:** `inv-laptop` - 0 units available.

**Supplier offers:**

| Offer | Supplier | Active | Quantity available | Unit price | Delivery |
|---|---|---:|---:|---:|---|
| `lap-a` | Demo Enterprise Supply | Yes | 20 | EGP 28,000 | 2026-12-26 |
| `lap-b` | Demo Hardware Partners | Yes | 12 | EGP 29,000 | 2026-12-21 |
| `lap-c` | Demo Secure Systems | Yes | 8 | EGP 30,000 | 2026-12-22 |
| `lap-inactive` | Demo Inactive Vendor | No | 100 | EGP 10,000 | 2026-12-19 |

## PROC-004

**Request:** Plan three rack servers by December 23 without exceeding EGP 200,000. If that cannot be done, report why.

- Product: Rack Server (`server`)
- Quantity: 3
- Deadline: 2026-12-23
- Maximum budget: EGP 200,000 (20,000,000 minor units)
- Tenant: Tenant A

**Inventory:** `inv-server` - 1 unit available.

**Supplier offers:**

| Offer | Supplier | Active | Quantity available | Unit price | Delivery |
|---|---|---:|---:|---:|---|
| `srv-a` | Demo Enterprise Supply | Yes | 3 | EGP 180,000 | 2026-12-22 |
| `srv-c` | Demo Secure Systems | Yes | 2 | EGP 200,000 | 2026-12-21 |

## PROC-022

**Request:** We urgently need three rack servers no later than December 21. Use stock first, even if the eligible supplier is more expensive than a later offer.

- Product: Rack Server (`server`)
- Quantity: 3
- Deadline: 2026-12-21
- Maximum budget: EGP 450,000 (45,000,000 minor units)
- Tenant: Tenant A

**Inventory:** `inv-server` - 1 unit available.

**Supplier offers:**

| Offer | Supplier | Active | Quantity available | Unit price | Delivery |
|---|---|---:|---:|---:|---|
| `srv-a` | Demo Enterprise Supply | Yes | 3 | EGP 180,000 | 2026-12-22 |
| `srv-c` | Demo Secure Systems | Yes | 2 | EGP 200,000 | 2026-12-21 |

## PROC-001

**Request:** We need ten developer laptops by December 23. Use the available inventory first and stay within the request budget.

- Product: Developer Laptop (`laptop`)
- Quantity: 10
- Deadline: 2026-12-23
- Maximum budget: EGP 180,000 (18,000,000 minor units)
- Tenant: Tenant B

**Inventory:** `inv-laptop` - 4 units available.

**Supplier offers:**

| Offer | Supplier | Active | Quantity available | Unit price | Delivery |
|---|---|---:|---:|---:|---|
| `lap-a` | Demo Tech Wholesale | Yes | 8 | EGP 24,000 | 2026-12-20 |
| `lap-b` | Demo Office Equipment | Yes | 10 | EGP 26,000 | 2026-12-21 |

## Measurement procedure

1. Give the participant this packet only. Record one manual attempt per case; do not show the coordinator run map or any Gemini results.
2. Start a stopwatch when the participant first sees the complete case. Stop when they submit a written decision or explicit no-plan recommendation. Record elapsed seconds; do not estimate or backfill missing times.
3. Record the proposed decision, including quantities and sources where applicable. Record the proposed procurement total in EGP (inventory is zero-cost); use `N/A` if no purchase total is proposed and explain in the decision field. This is procurement cost, not staff labor cost.
4. After locking the time and decision, have a reviewer assess correctness and constraint adherence using the request and source facts, without access to Gemini outputs. Use `correct` / `incorrect` / `uncertain` for correctness and `adherent` / `violation` / `uncertain` for constraint adherence.
5. Keep the results blank until an actual manual session is performed. Do not infer completion times, labor rates, or cost results.

Record measurements in `manual_procurement_measurements_template.csv`. The Gemini comparison keys are in the separate coordinator-only `gemini_v2_run_map_coordinator_only.csv`.
