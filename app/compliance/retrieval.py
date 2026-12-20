"""Policy retrieval over a small, structured policy table. No vector store.

Three retrievers are implemented so the choice can be measured (recall@k):
  keyword       - count of shared query/document terms (baseline)
  bm25          - Okapi BM25 over title + keywords + body
  bm25_category - BM25, restricted to an explicit category when one is given
"""
from __future__ import annotations

import math
import re
from collections import Counter

STOPWORDS = set("""a an and are as at be by can do does for from has have how i if in into is it its
may me must my no not of on or our should so than that the their them then there these this to
us was we what when which who will with would you your any all also need needs""".split())

def tokenize(text: str) -> list[str]:
    out = []
    for t in re.findall(r"[a-z0-9]+", (text or "").lower()):
        if t in STOPWORDS:
            continue
        if len(t) > 4 and t.endswith("ies"):
            t = t[:-3] + "y"
        elif len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        out.append(t)
    return out

def doc_text(p: dict) -> str:
    return " ".join([p.get("title", ""), p.get("keywords", ""), p.get("category", ""), p.get("body", "")])

class PolicyIndex:
    def __init__(self, policies: list[dict], k1: float = 1.4, b: float = 0.75):
        self.policies = policies
        self.docs = [tokenize(doc_text(p)) for p in policies]
        self.k1, self.b = k1, b
        self.avgdl = (sum(map(len, self.docs)) / len(self.docs)) if self.docs else 0.0
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in self.docs]

    def _bm25(self, q: list[str], i: int) -> float:
        tf, dl, s = self.tf[i], len(self.docs[i]), 0.0
        for t in q:
            if t in tf:
                f = tf[t]
                s += self.idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1)))
        return s

    def search(self, query: str, top_k: int = 5, *, method: str = "bm25", category: str | None = None) -> list[dict]:
        q = tokenize(query)
        scored = []
        for i, p in enumerate(self.policies):
            if method == "bm25_category" and category and p.get("category") != category:
                continue
            if method == "keyword":
                score = float(len(set(q) & set(self.docs[i])))
            else:
                score = self._bm25(q, i)
            if score > 0:
                scored.append((score, p["id"], p))
        scored.sort(key=lambda x: (-x[0], x[1]))
        return [dict(p, score=round(s, 4)) for s, _, p in scored[:top_k]]
