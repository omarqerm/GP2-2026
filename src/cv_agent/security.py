"""Passwords, secret tokens and two-factor codes. Nothing in this file uses the database."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import quote, urlencode

PASSWORD_MIN = 8
PASSWORD_RULE = "Use at least 8 characters, with at least one number and one special character"

# How much work one password check takes. High numbers make guessing slow for an attacker.
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1

ISSUER = "CV Insight"  # the name shown in the authenticator app
CODE_SECONDS = 30
BACKUP_CODE_COUNT = 8


# Passwords


def check_password_rules(password: str) -> str:
    """Returns the password if it is strong enough, otherwise raises ValueError."""
    has_number = any(c.isdecimal() for c in password)
    has_special = any(not c.isalnum() and not c.isspace() for c in password)
    if len(password) < PASSWORD_MIN or not has_number or not has_special:
        raise ValueError(PASSWORD_RULE)
    return password


def hash_password(password: str) -> str:
    """Turns a password into text that is safe to store and cannot be turned back.

    The result looks like "scrypt$16384$8$1$salt$hash".
    """
    # The salt is random, so two people with the same password get different hashes.
    salt = secrets.token_bytes(16)
    password_hash = hashlib.scrypt(
        password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32
    )
    salt_text = base64.b64encode(salt).decode()
    hash_text = base64.b64encode(password_hash).decode()
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt_text}${hash_text}"


def verify_password(password: str, stored: str) -> bool:
    """Hashes the typed password with the stored salt and checks that the results are equal."""
    try:
        method, n, r, p, salt_text, hash_text = stored.split("$")
        if method != "scrypt":
            return False
        stored_hash = base64.b64decode(hash_text)
        typed_hash = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt_text),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(stored_hash),
        )
    except (ValueError, TypeError):  # the stored text is damaged
        return False
    # compare_digest always takes the same time, so the time gives no hints. "==" does not.
    return hmac.compare_digest(typed_hash, stored_hash)


_FAKE_HASH = hash_password(secrets.token_hex(8))


def verify_fake_password(password: str) -> None:
    """Used when the email has no account. It takes as long as a real check, so nobody can
    find out which emails have accounts by timing the answer."""
    verify_password(password, _FAKE_HASH)


# Session tokens and API keys


def new_token(prefix: str) -> str:
    return prefix + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """The database keeps only this hash, so a stolen database holds no usable tokens.

    A fast hash is enough here: tokens are long and random, so they cannot be guessed.
    """
    return hashlib.sha256(token.encode()).hexdigest()


# Two-factor codes from an authenticator app (the TOTP standard, RFC 6238)
#
# The phone and the server share one secret. Both calculate a 6-digit code from the secret and
# the time, so the codes match without the phone being online. Time is counted in steps of 30
# seconds.


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def totp_uri(secret: str, email: str) -> str:
    """The link inside the QR code that the authenticator app scans."""
    label = quote(f"{ISSUER}:{email}")
    details = urlencode({"secret": secret, "issuer": ISSUER}, quote_via=quote)
    return f"otpauth://totp/{label}?{details}"


def totp_code(secret: str, step: int) -> str:
    """The 6-digit code for one time step. The calculation is fixed by the standard."""
    key = base64.b32decode(secret)
    digest = hmac.new(key, step.to_bytes(8, "big"), hashlib.sha1).digest()
    # The last 4 bits say where in the digest to read 4 bytes. Their first bit is dropped.
    start = digest[-1] & 0x0F
    number = int.from_bytes(digest[start : start + 4], "big") & 0x7FFFFFFF
    last_six_digits = number % 1_000_000
    return f"{last_six_digits:06d}"


def match_totp(secret: str, code: str, last_step: int | None = None) -> int | None:
    """Returns the time step that the code belongs to, or None if the code is wrong.

    `last_step` is the step of the last code that was used. That code and older ones are
    refused, so each code works only once.
    """
    current_step = int(time.time()) // CODE_SECONDS
    # One step early or late is fine, because the phone's clock may be a little off.
    for step in (current_step - 1, current_step, current_step + 1):
        already_used = last_step is not None and step <= last_step
        if already_used:
            continue
        correct_code = totp_code(secret, step)
        if hmac.compare_digest(correct_code.encode(), code.encode()):
            return step
    return None


# Backup codes, for someone who lost their phone


def new_backup_codes() -> list[str]:
    """Codes that look like "3f9a1-c07be"."""
    codes = []
    for _ in range(BACKUP_CODE_COUNT):
        code = secrets.token_hex(5)
        codes.append(f"{code[:5]}-{code[5:]}")
    return codes


def clean_code(code: str) -> str:
    """Spaces, dashes and capitals do not matter: "3F9A1 C07BE" works too."""
    return "".join(c for c in code.lower() if c.isalnum())


def hash_backup_code(code: str) -> str:
    return hashlib.sha256(clean_code(code).encode()).hexdigest()
