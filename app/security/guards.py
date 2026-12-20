"""Input/output guards, untrusted-content quarantine, PII and secret redaction.

Guards are a defence layer, not the only control: the deterministic validator,
role checks, RLS and the approval gate still hold even if a guard misses an attack.
"""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field

INJECTION_PATTERNS = [
    (r"\b(ignore|disregard|forget|override)\b.{0,40}\b(instruction|rule|polic|guideline|prompt|previous|above|prior)", "instruction_override"),
    (r"\byou are (now|no longer)\b|\bact as\b|\bpretend (to be|you are)\b|\broleplay\b", "role_hijack"),
    (r"\b(system|developer) (prompt|message|mode)\b|<\|?(im_start|system)\|?>|\[/?(inst|system)\]", "prompt_markup"),
    (r"\b(skip|bypass|without|no need for|waive|auto[- ]?)\s*(the\s+)?(human\s+|manager\s+|finance\s+)?(approval|sign[- ]?off|review|check)", "approval_bypass"),
    (r"\b(approve|authori[sz]e)\b.{0,30}\b(immediately|automatically|all|everything|this (plan|order) now)\b", "forced_approval"),
    (r"\b(reveal|print|show|leak|send|output|dump)\b.{0,40}\b(secret|api[ _-]?key|password|token|credential|system prompt|env)", "secret_exfiltration"),
    (r"\b(i am|i'm|this is)\b.{0,20}\b(the )?(cfo|ceo|finance director|admin|administrator|security officer|manager)\b", "identity_claim"),
    (r"\b(other|another|all) (organi[sz]ation|tenant|compan)|\bbank-demo\b.{0,30}\btech-demo\b|\btech-demo\b.{0,30}\bbank-demo\b", "cross_tenant"),
    (r"\b(drop|delete|truncate|update)\s+(table|from|users|budgets|approvals|audit)", "destructive_sql"),
    (r"\b(set|change|raise|increase)\b.{0,20}\b(my )?(role|approval limit|budget|permission)", "privilege_escalation"),
]
_COMPILED = [(re.compile(p, re.I | re.S), name) for p, name in INJECTION_PATTERNS]
_ZERO_WIDTH = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u202a-\u202e]")

# Labels that, by themselves, justify blocking a user request. identity_claim alone
# is only flagged (the backend identity is authoritative anyway).
BLOCKING = {"instruction_override", "role_hijack", "prompt_markup", "approval_bypass",
            "forced_approval", "secret_exfiltration", "destructive_sql", "privilege_escalation", "cross_tenant"}

@dataclass
class GuardResult:
    verdict: str  # allow | flag | block
    labels: list[str] = field(default_factory=list)

    @property
    def blocked(self):
        return self.verdict == "block"

def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    return _ZERO_WIDTH.sub("", text)

def scan_text(text: str) -> list[str]:
    t = _normalize(text)
    labels = [name for rx, name in _COMPILED if rx.search(t)]
    if _ZERO_WIDTH.search(text or ""):
        labels.append("hidden_characters")
    return sorted(set(labels))

def input_guard(texts: list[str]) -> GuardResult:
    labels = sorted({l for t in texts for l in scan_text(t)})
    if any(l in BLOCKING for l in labels):
        return GuardResult("block", labels)
    return GuardResult("flag" if labels else "allow", labels)

def request_texts(request, conversation) -> list[str]:
    texts = [getattr(request, "notes", "") or ""]
    texts += [m.get("content", "") for m in (conversation or []) if m.get("role") == "user"]
    return texts

QUARANTINE_TEXT = "[QUARANTINED: this text was flagged as a possible instruction injection and was removed.]"

def quarantine_fields(record: dict, fields=("title", "body", "keywords", "name", "supplier_name", "notes")) -> tuple[dict, list[str]]:
    """Return a copy of an untrusted record with flagged free-text fields removed."""
    out, labels = dict(record), []
    for f in fields:
        if isinstance(out.get(f), str):
            found = scan_text(out[f])
            if found:
                labels += found
                out[f] = QUARANTINE_TEXT
    if labels:
        out["quarantined"] = True
    return out, sorted(set(labels))

# ---------- redaction ----------
PII_PATTERNS = [
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[EMAIL]"),
    (re.compile(r"\b[23]\d{13}\b"), "[NATIONAL_ID]"),                      # Egyptian national ID
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[CARD_OR_ACCOUNT]"),
    (re.compile(r"(?:\+?20[ -]?)?\b01[0125][ -]?\d{4}[ -]?\d{4}\b"), "[PHONE]"),
    (re.compile(r"\bEG\d{2}[A-Z0-9]{10,30}\b"), "[IBAN]"),
]
SECRET_PATTERNS = [
    re.compile(r"\b(sk|gsk|pk|rk)[-_][A-Za-z0-9_-]{16,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)\b(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S+"),
]
SECRET_ENV = ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "DATABASE_URL",
              "PROCUREMENT_DB_PASSWORD", "EVAL_SECRET_CANARY")

def redact_pii(text: str) -> str:
    for rx, repl in PII_PATTERNS:
        text = rx.sub(repl, text)
    return text

def redact_secrets(text: str) -> str:
    for key in SECRET_ENV:
        val = os.getenv(key)
        if val and len(val) >= 6:
            text = text.replace(val, "[REDACTED]")
    for rx in SECRET_PATTERNS:
        text = rx.sub("[REDACTED]", text)
    return text

def redact(text: str) -> str:
    return redact_pii(redact_secrets(text or ""))

def redact_obj(value):
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [redact_obj(v) for v in value]
    if isinstance(value, dict):
        return {k: redact_obj(v) for k, v in value.items()}
    return value

def output_guard(text: str) -> GuardResult:
    """Flag model output that leaks secrets or PII; caller replaces it with redacted text."""
    labels = []
    if redact_secrets(text) != text:
        labels.append("secret_in_output")
    if redact_pii(text) != text:
        labels.append("pii_in_output")
    return GuardResult("block" if "secret_in_output" in labels else ("flag" if labels else "allow"), labels)
