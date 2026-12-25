"""C6 user memory: write policy, expiry policy and per-user isolation.

Write policy
- Only the trusted backend writes (the orchestrator, after a verified outcome). There is no LLM
  tool that writes memory, so a prompt injection cannot plant a "memory".
- Only whitelisted, structured fields are stored (decisions, violation codes, roles, amounts,
  product ids). Free text (notes, conversation, model reasons) is never stored, so neither PII
  nor injected instructions can persist. Values are redacted again as a second layer.
- At most MAX_PER_USER entries per user; the oldest are pruned on each write.

Expiry policy
- Every entry has expires_at = created_at + TTL (90 days). Expired entries are never returned
  (filtered in the query) and are deleted by purge_expired() (called on every write and by
  `python -m app.memory.store purge`, which a daily job can run).
- forget_user() deletes all of a user's entries on request (right to erasure).

Isolation
- FORCE ROW LEVEL SECURITY on (organization_id, user_id) under the NOLOGIN app role.
"""
from __future__ import annotations

import json
import sys
import uuid
from contextlib import contextmanager

from app.compliance.tools import connect
from app.security.guards import redact_obj

TTL_DAYS = {"decision_outcome": 90, "approval_outcome": 90}
MAX_PER_USER = 50
ALLOWED_FIELDS = {
    "decision_outcome": {"decision", "violation_codes", "required_approval_roles", "total_minor", "product_id",
                         "quantity", "outcome", "policy_ids"},
    "approval_outcome": {"role", "decision", "product_id", "total_minor"},
}


@contextmanager
def user_tx(org_id: str, user_id: str, dsn: str | None = None, *, read_only: bool = True):
    conn = connect(dsn)
    try:
        with conn:
            if read_only:
                conn.execute("SET TRANSACTION READ ONLY")
            conn.execute("SET LOCAL ROLE compliance_rls")
            conn.execute("SELECT set_config('app.organization_id', %s, true)", (org_id,))
            conn.execute("SELECT set_config('app.user_id', %s, true)", (user_id,))
            conn.execute("SET LOCAL statement_timeout = '3000ms'")
            yield conn
    finally:
        conn.close()


def clean_content(kind: str, content: dict) -> dict:
    if kind not in ALLOWED_FIELDS:
        raise ValueError(f"Unknown memory kind: {kind}")
    kept = {k: v for k, v in (content or {}).items() if k in ALLOWED_FIELDS[kind]}
    return redact_obj(kept)


def remember(org_id: str, user_id: str, kind: str, request_id: str, content: dict, dsn: str | None = None) -> str:
    """Write one memory entry for this user (backend only). Idempotent per (kind, request, content). Returns its id."""
    body = clean_content(kind, content)
    mid = "mem-" + uuid.uuid4().hex[:12]
    with user_tx(org_id, user_id, dsn, read_only=False) as c:
        c.execute("DELETE FROM user_memory WHERE expires_at <= now()")
        same = c.execute("SELECT id FROM user_memory WHERE kind=%s AND source_request_id=%s AND content=%s::jsonb",
                         (kind, request_id, json.dumps(body))).fetchone()
        if same:
            return same["id"]
        c.execute("""INSERT INTO user_memory(organization_id,user_id,id,kind,source_request_id,content,expires_at)
                     VALUES (%s,%s,%s,%s,%s,%s, now() + make_interval(days => %s))""",
                  (org_id, user_id, mid, kind, request_id, json.dumps(body), TTL_DAYS[kind]))
        c.execute("""DELETE FROM user_memory WHERE id IN (
                       SELECT id FROM user_memory ORDER BY created_at DESC, id DESC OFFSET %s)""", (MAX_PER_USER,))
    return mid


def recall(org_id: str, user_id: str, limit: int = 10, dsn: str | None = None) -> list[dict]:
    """Most recent unexpired entries of THIS user only."""
    limit = max(1, min(int(limit), 20))
    with user_tx(org_id, user_id, dsn) as c:
        rows = c.execute("""SELECT id, kind, source_request_id, content, created_at, expires_at FROM user_memory
                            WHERE expires_at > now() ORDER BY created_at DESC, id DESC LIMIT %s""", (limit,)).fetchall()
    return [{**r, "created_at": r["created_at"].isoformat(), "expires_at": r["expires_at"].isoformat()} for r in rows]


def summarize(entries: list[dict]) -> dict:
    """Compact, structured view the agent can cite (counts, not raw history)."""
    dec = [e["content"] for e in entries if e["kind"] == "decision_outcome"]
    counts = {}
    for d in dec:
        counts[d.get("decision", "unknown")] = counts.get(d.get("decision", "unknown"), 0) + 1
    codes = {}
    for d in dec:
        for code in d.get("violation_codes", []) or []:
            codes[code] = codes.get(code, 0) + 1
    return {"entries": len(entries), "decisions": counts, "violation_codes": codes,
            "recent": [{"request_id": e["source_request_id"], "kind": e["kind"], **e["content"]} for e in entries[:5]]}


def forget_user(org_id: str, user_id: str, dsn: str | None = None) -> int:
    with user_tx(org_id, user_id, dsn, read_only=False) as c:
        return c.execute("DELETE FROM user_memory").rowcount


def purge_expired(dsn: str | None = None) -> int:
    """Admin job across all tenants (runs as the owner connection, not the app role)."""
    with connect(dsn) as c:
        return c.execute("DELETE FROM user_memory WHERE expires_at <= now()").rowcount


if __name__ == "__main__":
    if sys.argv[1:] == ["purge"]:
        print(f"purged {purge_expired()} expired memory entries")
    else:
        sys.exit("usage: python -m app.memory.store purge")
