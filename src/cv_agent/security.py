from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import quote, urlencode

PASSWORD_MIN = 8
PASSWORD_RULE = "Use at least 8 characters, with at least one number and one special character"

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1

ISSUER = "CV Insight"
CODE_SECONDS = 30
BACKUP_CODE_COUNT = 8


def check_password_rules(password: str) -> str:
    has_number = any(c.isdecimal() for c in password)
    has_special = any(not c.isalnum() and not c.isspace() for c in password)
    if len(password) < PASSWORD_MIN or not has_number or not has_special:
        raise ValueError(PASSWORD_RULE)
    return password


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    password_hash = hashlib.scrypt(
        password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32
    )
    salt_text = base64.b64encode(salt).decode()
    hash_text = base64.b64encode(password_hash).decode()
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt_text}${hash_text}"


def verify_password(password: str, stored: str) -> bool:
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
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(typed_hash, stored_hash)


_FAKE_HASH = hash_password(secrets.token_hex(8))


def verify_fake_password(password: str) -> None:
    """Takes as long as a real check, so timing does not show which emails exist."""
    verify_password(password, _FAKE_HASH)


def new_token(prefix: str) -> str:
    return prefix + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Only this hash is saved, so a stolen database holds no usable tokens."""
    return hashlib.sha256(token.encode()).hexdigest()


# Two-factor codes (TOTP, RFC 6238): phone and server make them from a shared secret and the time.


def new_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def totp_uri(secret: str, email: str) -> str:
    label = quote(f"{ISSUER}:{email}")
    details = urlencode({"secret": secret, "issuer": ISSUER}, quote_via=quote)
    return f"otpauth://totp/{label}?{details}"


def totp_code(secret: str, step: int) -> str:
    key = base64.b32decode(secret)
    digest = hmac.new(key, step.to_bytes(8, "big"), hashlib.sha1).digest()
    start = digest[-1] & 0x0F
    number = int.from_bytes(digest[start : start + 4], "big") & 0x7FFFFFFF
    last_six_digits = number % 1_000_000
    return f"{last_six_digits:06d}"


def match_totp(secret: str, code: str, last_step: int | None = None) -> int | None:
    current_step = int(time.time()) // CODE_SECONDS
    for step in (current_step - 1, current_step, current_step + 1):
        already_used = last_step is not None and step <= last_step
        if already_used:
            continue
        correct_code = totp_code(secret, step)
        if hmac.compare_digest(correct_code.encode(), code.encode()):
            return step
    return None


def new_backup_codes() -> list[str]:
    codes = []
    for _ in range(BACKUP_CODE_COUNT):
        code = secrets.token_hex(5)
        codes.append(f"{code[:5]}-{code[5:]}")
    return codes


def clean_code(code: str) -> str:
    return "".join(c for c in code.lower() if c.isalnum())


def hash_backup_code(code: str) -> str:
    return hashlib.sha256(clean_code(code).encode()).hexdigest()
