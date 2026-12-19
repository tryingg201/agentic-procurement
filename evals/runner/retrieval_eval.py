"""C6: measure retrieval choices on labelled policy queries (recall@k, MRR).

python evals/runner/retrieval_eval.py            # reads policies from the database
Writes artifacts/retrieval/<run_id>.json and prints a comparison table.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.compliance.retrieval import PolicyIndex  # noqa: E402
from app.compliance.tools import tenant_tx  # noqa: E402

QUERIES = Path("evals/compliance/retrieval_queries.jsonl")
METHODS = [("keyword", False), ("bm25", False), ("bm25_category", True)]
KS = (1, 3, 5)

def load_policies(org):
    with tenant_tx(org) as conn:
        return list(conn.execute("SELECT id, category, title, body, keywords FROM procurement_policies "
                                 "WHERE status='active' AND approved_by IS NOT NULL").fetchall())

def evaluate(queries, policies_by_org):
    out = {}
    for method, use_cat in METHODS:
        rec = {k: 0.0 for k in KS}
        mrr = 0.0
        misses = []
        for q in queries:
            idx = PolicyIndex(policies_by_org[q["organization_id"]])
            hits = [h["id"] for h in idx.search(q["query"], max(KS), method=method, category=q["category"] if use_cat else None)]
            rel = set(q["relevant"])
            for k in KS:
                rec[k] += len(rel & set(hits[:k])) / len(rel)
            rank = next((i + 1 for i, h in enumerate(hits) if h in rel), None)
            mrr += 1 / rank if rank else 0
            if not rel & set(hits[:3]):
                misses.append(q["id"])
        n = len(queries)
        out[method] = {**{f"recall@{k}": round(rec[k] / n, 3) for k in KS}, "mrr": round(mrr / n, 3), "misses_at_3": misses}
    return out

def main():
    queries = [json.loads(l) for l in QUERIES.read_text(encoding="utf-8").splitlines() if l.strip()]
    pol = {org: load_policies(org) for org in {q["organization_id"] for q in queries}}
    res = evaluate(queries, pol)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = Path("artifacts/retrieval"); folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{run_id}.json").write_text(json.dumps({"queries": len(queries), "results": res}, indent=2), encoding="utf-8")
    print(f"{len(queries)} queries")
    print(f"{'method':<15}" + "".join(f"{'recall@'+str(k):>11}" for k in KS) + f"{'MRR':>8}")
    for m, r in res.items():
        print(f"{m:<15}" + "".join(f"{r['recall@'+str(k)]:>11.3f}" for k in KS) + f"{r['mrr']:>8.3f}   misses@3: {r['misses_at_3']}")
    floor = float(os.getenv("MIN_RECALL5", "0"))
    if res["bm25"]["recall@5"] < floor:
        sys.exit(f"RETRIEVAL GATE FAILED: bm25 recall@5 {res['bm25']['recall@5']} < {floor}")

if __name__ == "__main__":
    main()
