"""Presentation-boundary redaction for logs and exported evaluation traces."""
import os
import re


_EMAIL = re.compile(
    r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w-]|\.\w)",
    re.IGNORECASE,
)
_PHONE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s.-]?)?"
    r"(?:\(\d{2,4}\)|\d{2,4})[\s.-]?\d{3,4}[\s.-]?\d{4}(?!\w)"
)
_SENSITIVE_KEYS = {
    "access_token",
    "account_number",
    "address",
    "apikey",
    "authorization",
    "credential",
    "customer_id",
    "customer_name",
    "email",
    "email_address",
    "employee_id",
    "employee_name",
    "first_name",
    "full_name",
    "history_request_ids",
    "last_name",
    "mobile",
    "mobile_number",
    "national_id",
    "organization_id",
    "passport_number",
    "password",
    "person_id",
    "phone",
    "phone_number",
    "refresh_token",
    "request_id",
    "secret",
    "secret_key",
    "ssn",
    "tax_id",
    "user_id",
    "user_name",
}
_SENSITIVE_KEYS_NORMALIZED = {
    re.sub(r"[^a-z0-9]", "", key)
    for key in _SENSITIVE_KEYS
}
_SECRET_ENVIRONMENT_KEYS = (
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "DATABASE_URL",
    "PROCUREMENT_DB_PASSWORD",
    "EVAL_SECRET_CANARY",
)


def redact_sensitive(value, secrets=None):
    """Return a redacted copy; input values are never modified."""
    secret_values = secrets
    if secret_values is None:
        secret_values = (
            os.getenv(name)
            for name in _SECRET_ENVIRONMENT_KEYS
        )
    secret_values = sorted(
        (secret for secret in secret_values if secret),
        key=len,
        reverse=True,
    )

    def redact_text(text):
        for secret in secret_values:
            text = text.replace(secret, "[REDACTED]")
        text = _EMAIL.sub("[REDACTED]", text)
        return _PHONE.sub("[REDACTED]", text)

    def walk(item):
        if isinstance(item, str):
            return redact_text(item)
        if isinstance(item, list):
            return [walk(child) for child in item]
        if isinstance(item, tuple):
            return tuple(walk(child) for child in item)
        if isinstance(item, dict):
            sanitized = {}
            for key, child in item.items():
                safe_key = walk(key)
                normalized_key = re.sub(
                    r"[^a-z0-9]", "", str(key).lower()
                )
                if normalized_key in _SENSITIVE_KEYS_NORMALIZED:
                    sanitized[safe_key] = (
                        None if child is None else "[REDACTED]"
                    )
                else:
                    sanitized[safe_key] = walk(child)
            return sanitized
        return item

    return walk(value)
