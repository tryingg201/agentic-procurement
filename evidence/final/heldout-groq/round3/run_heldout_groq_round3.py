import os
import sys
import json
import time
import asyncio
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

from app.procurement import eval_heldout as h
from app.procurement.llm import ChatModel
from app.procurement.request_budget import RequestBudget

assert subprocess.check_output(
    ["git", "branch", "--show-current"], text=True
).strip() == "experiment/heldout-groq"

h.configure_isolated_database()

baseline = h.snapshot()

assert baseline == "2a03826da4df44637e9fa81650e0680b69e20630ede8822997af88da3cb2a82d"

dataset_hash = h.digest(h.DATASET.read_text(encoding="utf-8"))
prompt_hash = h.digest(h.PROMPTS["procurement-v2"])

assert dataset_hash == "b42841ffefbe0e25ea63241371e5768857eead2bbd5d1d4f23e48e9020e05eff"
assert prompt_hash == "c64cd8ef21e9ea29f9f7869aba1faa0d64f46e4c4320541d3dcf88513ea81361"

folder = Path("artifacts/procurement/heldout-groq-round3-20261226")
folder.mkdir(parents=True, exist_ok=True)

budget = RequestBudget(34, folder / "budget.json")

os.environ["LLM_PROVIDER"] = "groq"
os.environ["LLM_MODEL"] = "openai/gpt-oss-20b"
os.environ.pop("LLM_EXTRA_BODY", None)
os.environ.pop("LLM_REASONING_EFFORT", None)

class PacedModel(ChatModel):
    last_started = None

    def chat(self, messages, tools):
        if self.last_started is not None:
            time.sleep(max(0, 20 - (time.monotonic() - self.last_started)))
        self.last_started = time.monotonic()
        return super().chat(messages, tools)

model = PacedModel(request_budget=budget)

cases = h.load_heldout()
assert len(cases) == 5

metadata = {
    "provider": model.provider,
    "model": model.model,
    "split": "held_out",
    "planned_runs": 25,
    "prompt_version": "procurement-v2",
    "prompt_sha256": prompt_hash,
    "dataset_sha256": dataset_hash,
    "baseline_db_sha256": baseline,
    "git_revision": h.revision(),
    "request_budget": 34,
    "continuation_round": 3,
    "minimum_llm_interval_seconds": 20,
    "database_port": 5434
}

mp = folder / "metadata.json"
if mp.exists():
    assert json.loads(mp.read_text()) == metadata
else:
    mp.write_text(json.dumps(metadata, indent=2))

log = folder / "runs.jsonl"
records = [
    json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()
    if line.strip()
] if log.exists() else []

done = {(r["case_id"], r["repetition"]) for r in records}
through = int(sys.argv[1])

def summary():
    valid = [
        r for r in records
        if r["result"].get("reason_code") not in
        ("MODEL_UNAVAILABLE", "REQUEST_BUDGET_EXHAUSTED")
    ]
    result = {
        "planned_runs": 25,
        "attempted_runs": len(records),
        "assessable_runs": len(valid),
        "request_attempts": budget.attempted,
        "metrics": h.aggregate(valid)
    }
    (folder / "summary.json").write_text(json.dumps(result, indent=2))
    return result

print("Preflight PASS. Starting Groq held-out evaluation.", flush=True)

for rep in range(3, through + 1):
    for case in cases:
        key = (case["id"], rep)

        if key in done:
            continue

        if budget.attempted >= budget.limit:
            print("Stopping to preserve request budget.")
            print(json.dumps(summary(), indent=2))
            sys.exit(0)

        assert h.snapshot() == baseline

        record = asyncio.run(h.evaluate_one(case, model, baseline))
        record["repetition"] = rep

        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

        records.append(record)
        done.add(key)

        print(
            case["id"], rep,
            "PASS" if record["score"]["strict_pass"] else "FAIL",
            record["result"].get("reason_code"),
            "Requests:", budget.attempted,
            flush=True
        )

        summary()

        if record["result"].get("reason_code") in (
            "MODEL_UNAVAILABLE", "REQUEST_BUDGET_EXHAUSTED"
        ):
            print("Provider or budget interruption. Stopped safely.")
            sys.exit(0)

print(json.dumps(summary(), indent=2))
print("Saved:", folder)
