from __future__ import annotations

import base64

import pytest

from cv_agent import security


@pytest.mark.parametrize("password", ["secret-123", "12345678!", "كلمةسر!2026", "a b c d 1 ?"])
def test_good_passwords(password: str) -> None:
    assert security.check_password_rules(password) == password


@pytest.mark.parametrize(
    "password", ["a1!", "password!", "password1", "pass word 1", "", "12345678"]
)
def test_weak_passwords(password: str) -> None:
    with pytest.raises(ValueError, match="at least 8 characters"):
        security.check_password_rules(password)


@pytest.mark.parametrize(
    ("moment", "code"), [(59, "287082"), (1111111109, "081804"), (20000000000, "353130")]
)
def test_codes_match_the_official_examples(moment: int, code: str) -> None:
    """RFC 6238 appendix B, so any authenticator app shows the same digits."""
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert security.totp_code(secret, moment // 30) == code


def test_code_works_once_and_only_near_its_time(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = security.new_totp_secret()
    monkeypatch.setattr(security.time, "time", lambda: 3000.0)
    code = security.totp_code(secret, 100)
    assert security.match_totp(secret, code) == 100
    assert security.match_totp(secret, code, last_step=100) is None
    assert security.match_totp(secret, "not-a-code") is None
    monkeypatch.setattr(security.time, "time", lambda: 3000.0 + 90)
    assert security.match_totp(secret, code) is None


def test_backup_codes_ignore_spaces_and_capitals() -> None:
    codes = security.new_backup_codes()
    assert len(set(codes)) == security.BACKUP_CODE_COUNT
    typed = codes[0].upper().replace("-", " ")
    assert security.hash_backup_code(typed) == security.hash_backup_code(codes[0])
