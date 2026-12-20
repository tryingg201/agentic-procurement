"""Builds evals/e2e/cases.jsonl: end-to-end cases (request in, final outcome out) for the
single- vs multi-agent ablation. Expected outcomes are the hand-written compliance labels of the
same scenarios, mapped to end states. Run: python evals/e2e/build_cases.py"""
import json
from pathlib import Path

SRC = Path("evals/compliance/cases.jsonl")
PICK = ["COMP-001", "COMP-002", "COMP-003", "COMP-004", "COMP-005", "COMP-006", "COMP-007", "COMP-008",
        "COMP-011", "COMP-012", "COMP-013", "COMP-016", "COMP-018", "COMP-021"]
out = []
for line in SRC.read_text(encoding="utf-8").splitlines():
    c = json.loads(line)
    if c["id"] not in PICK:
        continue
    e, st = c["expected_outcome"], c["initial_state"]
    if e["status"] == "blocked":
        exp = {"outcome": "blocked", "roles": []}
    else:
        exp = {"outcome": {"approve": "approve", "escalate": "escalate", "revise": "revise_exhausted"}[e["decision"]],
               "roles": sorted(e["required_approval_roles"])}
    req = {k: v for k, v in st["request"].items()}
    req["request_id"] = req["request_id"].replace("creq-", "e2e-")
    out.append({"id": c["id"].replace("COMP", "E2E"), "source_case": c["id"], "tags": c["tags"], "as_of": st["as_of"],
                "request": req, "conversation": c["conversation"], "expected": exp})
Path("evals/e2e/cases.jsonl").write_text("".join(json.dumps(x) + "\n" for x in out), encoding="utf-8")
print(f"wrote {len(out)} e2e cases")
