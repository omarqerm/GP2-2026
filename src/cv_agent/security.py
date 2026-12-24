"""Password rules and two-factor codes, in one place.

Two-factor login uses the same standard as Google Authenticator and Microsoft Authenticator
(TOTP, RFC 6238). The server and the phone share a secret key. Both mix it with the current time
to get a 6-digit code that changes every 30 seconds, so no email, SMS or internet is needed.
"""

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
    """Return the password if it follows the rules, otherwise raise ValueError."""
    has_number = any(c.isdecimal() for c in password)
    has_special = any(not c.isalnum() and not c.isspace() for c in password)
    if len(password) < PASSWORD_MIN or not has_number or not has_special:
        raise ValueError(PASSWORD_RULE)
    return password


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def totp_uri(secret: str, email: str) -> str:
    """The text inside the QR code that the authenticator app scans."""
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
    """Return the time step the code belongs to, or None if the code is wrong.

    The codes just before and after the current one are accepted too, in case the phone's clock
    is slightly off. Steps up to `last_step` are refused, so a code only works once.
    """
    current = int(time.time()) // CODE_SECONDS
    for step in (current - 1, current, current + 1):
        if last_step is not None and step <= last_step:
            continue
        if hmac.compare_digest(totp_code(secret, step).encode(), code.encode()):
            return step
    return None


def new_backup_codes() -> list[str]:
    """One-time codes for signing in without the phone, like "3f9a1-c07be"."""
    raw = [secrets.token_hex(5) for _ in range(BACKUP_CODE_COUNT)]
    return [f"{code[:5]}-{code[5:]}" for code in raw]


def clean_code(code: str) -> str:
    """Ignore spaces, dashes and capitals, so "123 456" and "3F9A1 C07BE" both work."""
    return "".join(c for c in code.lower() if c.isalnum())


def hash_backup_code(code: str) -> str:
    return hashlib.sha256(clean_code(code).encode()).hexdigest()
