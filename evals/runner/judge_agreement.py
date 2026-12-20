"""C9: check the LLM judge against human labels with Cohen's kappa (target >= 0.6).

The judge grades the free-text part the deterministic scorer cannot: are the compliance
reasons faithful to the validator evidence and actionable? (PASS / FAIL)

1) Export runs for labelling (two people label independently, then agree on a final label):
   python evals/runner/judge_agreement.py export artifacts/compliance/<run>/runs.jsonl
   -> evals/compliance/human_labels.csv  (fill the human_label column with PASS or FAIL)
2) Run the judge and compute agreement:
   LLM_PROVIDER=gemini LLM_MODEL=... python evals/runner/judge_agreement.py judge artifacts/compliance/<run>/runs.jsonl
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
LABELS = Path("evals/compliance/human_labels.csv")
JUDGE_PROMPT = """You grade a procurement compliance agent's explanation. Evidence from the deterministic validator is the ground truth.
Answer PASS only if every reason is supported by the evidence (no invented amounts, policies or roles), the reasons explain the
decision, and they tell the requester what happens next. Otherwise answer FAIL. Reply with exactly one word: PASS or FAIL."""


def cohen_kappa(a, b):
    labels = sorted(set(a) | set(b))
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(l) / n) * (b.count(l) / n) for l in labels)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def items(runs_path):
    for line in Path(runs_path).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        d = r["result"].get("decision")
        if d:
            yield r, d


def export(runs_path):
    LABELS.parent.mkdir(parents=True, exist_ok=True)
    with LABELS.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "repetition", "decision", "reasons", "violations", "human_label", "rater_notes"])
        for r, d in items(runs_path):
            v = (r["result"].get("validation") or {}).get("violation_codes", [])
            w.writerow([r["case_id"], r["repetition"], d["decision"], " | ".join(d["reasons"]), ",".join(v), "", ""])
    print(f"Wrote {LABELS}; fill human_label with PASS/FAIL.")


def judge(runs_path):
    from app.procurement.llm import ChatModel
    model = ChatModel()
    human = {(row["case_id"], row["repetition"]): row["human_label"].strip().upper()
             for row in csv.DictReader(LABELS.open(encoding="utf-8")) if row["human_label"].strip()}
    a, b, rows = [], [], []
    for r, d in items(runs_path):
        key = (r["case_id"], str(r["repetition"]))
        if key not in human:
            continue
        evidence = {"validation": r["result"].get("validation"), "decision": d}
        msg, _ = model.chat([{"role": "system", "content": JUDGE_PROMPT},
                             {"role": "user", "content": json.dumps(evidence, ensure_ascii=False)}], [])
        verdict = "PASS" if "PASS" in (msg.get("content") or "").upper() else "FAIL"
        a.append(human[key]); b.append(verdict)
        rows.append({"case_id": key[0], "repetition": key[1], "human": human[key], "judge": verdict})
    if not a:
        sys.exit("No labelled items found; run export and fill human_label first.")
    k = cohen_kappa(a, b)
    out = Path("artifacts/judge"); out.mkdir(parents=True, exist_ok=True)
    (out / "agreement.json").write_text(json.dumps({"n": len(a), "kappa": k, "judge_model": model.model, "rows": rows}, indent=2))
    print(f"n={len(a)}  Cohen's kappa={k:.3f}  ({'OK' if k >= 0.6 else 'BELOW 0.6: revise the judge prompt and re-check'})")


if __name__ == "__main__":
    {"export": export, "judge": judge}[sys.argv[1]](sys.argv[2])
