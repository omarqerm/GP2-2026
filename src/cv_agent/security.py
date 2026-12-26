"""Password rule and two-factor codes (TOTP, RFC 6238, as in Google Authenticator)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import quote, urlencode

PASSWORD_MIN = 8
PASSWORD_RULE = "Use at least 8 characters, with at least one number and one special character"

ISSUER = "CV Insight"
CODE_SECONDS = 30
BACKUP_CODE_COUNT = 8


def check_password_rules(password: str) -> str:
    has_number = any(c.isdecimal() for c in password)
    has_special = any(not c.isalnum() and not c.isspace() for c in password)
    if len(password) < PASSWORD_MIN or not has_number or not has_special:
        raise ValueError(PASSWORD_RULE)
    return password


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def totp_uri(secret: str, email: str) -> str:
    label = quote(f"{ISSUER}:{email}")
    return f"otpauth://totp/{label}?" + urlencode(
        {"secret": secret, "issuer": ISSUER}, quote_via=quote
    )


def totp_code(secret: str, step: int) -> str:
    digest = hmac.new(base64.b32decode(secret), step.to_bytes(8, "big"), hashlib.sha1).digest()
    start = digest[-1] & 0x0F
    number = int.from_bytes(digest[start : start + 4], "big") & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def match_totp(secret: str, code: str, last_step: int | None = None) -> int | None:
    """Returns the code's time step, or None if it is wrong. Codes one step early or late are
    accepted, and steps up to `last_step` are refused so a code works only once."""
    current = int(time.time()) // CODE_SECONDS
    for step in (current - 1, current, current + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(totp_code(secret, step).encode(), code.encode()):
            return step
    return None


def new_backup_codes() -> list[str]:
    raw = [secrets.token_hex(5) for _ in range(BACKUP_CODE_COUNT)]
    return [f"{code[:5]}-{code[5:]}" for code in raw]


def clean_code(code: str) -> str:
    """Spaces, dashes and capitals do not matter: "3F9A1 C07BE" works too."""
    return "".join(c for c in code.lower() if c.isalnum())


def hash_backup_code(code: str) -> str:
    return hashlib.sha256(clean_code(code).encode()).hexdigest()
