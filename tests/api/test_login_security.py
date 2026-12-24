from __future__ import annotations

import time

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text

from cv_agent import security
from cv_agent.api import ratelimit
from cv_agent.config import Settings
from cv_agent.db.engine import Database
from tests.api.test_accounts import _bearer, _make_admin, _register

PASSWORD = "secret-123"


async def _login(
    client: AsyncClient, email: str, password: str = PASSWORD, **extra: str
) -> Response:
    return await client.post("/auth/login", json={"email": email, "password": password, **extra})


def _error(r: Response) -> str:
    return r.json()["error"]["code"]


async def _turn_on(client: AsyncClient, token: str) -> tuple[str, list[str]]:
    setup = await client.post("/auth/2fa/setup", headers=_bearer(token))
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    assert (
        setup.json()["uri"].startswith("otpauth://totp/CV%20Insight")
        and secret in setup.json()["uri"]
    )
    # The previous code is still valid, which leaves the current one for signing in.
    code = security.totp_code(secret, int(time.time()) // 30 - 1)
    r = await client.post("/auth/2fa/enable", json={"code": code}, headers=_bearer(token))
    assert r.status_code == 200, r.text
    return secret, r.json()["backup_codes"]


@pytest.mark.parametrize("password", ["short1!", "no-number-here", "nospecial123"])
async def test_weak_password_is_refused_at_sign_up(anon_client: AsyncClient, password: str) -> None:
    body = {"first_name": "A", "last_name": "B", "email": "a@b.co", "password": password}
    r = await anon_client.post("/auth/register", json=body)
    assert r.status_code == 422 and password not in r.text


async def test_account_locks_after_five_wrong_passwords(
    anon_client: AsyncClient, db: Database
) -> None:
    await _register(anon_client, "lock@example.com")
    for _ in range(5):
        assert (
            _error(await _login(anon_client, "lock@example.com", "wrong")) == "invalid_credentials"
        )
    r = await _login(anon_client, "lock@example.com")
    assert r.status_code == 429 and _error(r) == "account_locked"

    async with db.engine.begin() as conn:
        await conn.execute(text("UPDATE users SET locked_until = now() - interval '1 second'"))
    assert (await _login(anon_client, "lock@example.com")).status_code == 200


async def test_two_factor_login(anon_client: AsyncClient) -> None:
    token = (await _register(anon_client, "two@example.com"))["access_token"]
    r = await anon_client.post("/auth/2fa/enable", json={"code": "123456"}, headers=_bearer(token))
    assert r.status_code == 422  # no QR code asked for yet
    secret, backup = await _turn_on(anon_client, token)
    again = await anon_client.post("/auth/2fa/setup", headers=_bearer(token))
    assert again.status_code == 409  # a signed-in browser cannot swap the phone

    r = await _login(anon_client, "two@example.com")
    assert r.status_code == 401 and _error(r) == "two_factor_required"
    r = await _login(anon_client, "two@example.com", "wrong", code="123456")
    assert _error(r) == "invalid_credentials"
    assert (
        _error(await _login(anon_client, "two@example.com", code="nope"))
        == "invalid_two_factor_code"
    )

    code = security.totp_code(secret, int(time.time()) // 30)
    r = await _login(anon_client, "two@example.com", code=f"{code[:3]} {code[3:]}")
    assert r.status_code == 200, r.text
    me = (await anon_client.get("/auth/me", headers=_bearer(r.json()["access_token"]))).json()
    assert me["user"]["two_factor_enabled"] is True and secret not in str(me)
    r = await _login(anon_client, "two@example.com", code=code)
    assert _error(r) == "invalid_two_factor_code"  # the same code does not work twice

    assert (await _login(anon_client, "two@example.com", code=backup[0])).status_code == 200
    r = await _login(anon_client, "two@example.com", code=backup[0])
    assert _error(r) == "invalid_two_factor_code"


async def test_wrong_codes_lock_the_account(anon_client: AsyncClient) -> None:
    token = (await _register(anon_client, "guess@example.com"))["access_token"]
    await _turn_on(anon_client, token)
    for _ in range(5):
        assert (await _login(anon_client, "guess@example.com")).status_code == 401
        r = await _login(anon_client, "guess@example.com", code="nope")
        assert _error(r) == "invalid_two_factor_code"
    assert _error(await _login(anon_client, "guess@example.com", code="nope")) == "account_locked"


async def test_turning_two_factor_off_needs_the_password(anon_client: AsyncClient) -> None:
    token = (await _register(anon_client, "off@example.com"))["access_token"]
    await _turn_on(anon_client, token)
    r = await anon_client.post("/auth/2fa/disable", json={"password": "x"}, headers=_bearer(token))
    assert r.status_code == 403 and _error(r) == "wrong_password"
    r = await anon_client.post(
        "/auth/2fa/disable", json={"password": PASSWORD}, headers=_bearer(token)
    )
    assert r.status_code == 204
    assert (await _login(anon_client, "off@example.com")).status_code == 200


async def test_change_password_signs_out_other_devices(anon_client: AsyncClient) -> None:
    here = (await _register(anon_client, "pw@example.com"))["access_token"]
    other = (await _login(anon_client, "pw@example.com")).json()["access_token"]

    async def change(current: str, new: str) -> Response:
        return await anon_client.post(
            "/auth/password",
            json={"current_password": current, "new_password": new},
            headers=_bearer(here),
        )

    assert (await change("wrong", "better-456")).status_code == 403
    weak = await change(PASSWORD, "weakpassword")
    assert weak.status_code == 422 and "weakpassword" not in weak.text
    assert (await change(PASSWORD, "better-456")).status_code == 204
    assert (await anon_client.get("/auth/me", headers=_bearer(here))).status_code == 200
    assert (await anon_client.get("/auth/me", headers=_bearer(other))).status_code == 401
    assert (await _login(anon_client, "pw@example.com")).status_code == 401
    assert (await _login(anon_client, "pw@example.com", "better-456")).status_code == 200


async def test_api_keys_cannot_change_login_settings(
    anon_client: AsyncClient, client: AsyncClient
) -> None:
    token = (await _register(anon_client, "dev2@example.com", "integrator"))["access_token"]
    r = await anon_client.post("/v1/me/api-keys", json={"name": "k"}, headers=_bearer(token))
    key = {"X-API-Key": r.json()["key"]}
    assert (await anon_client.post("/auth/2fa/setup", headers=key)).status_code == 403
    assert (await client.post("/auth/2fa/setup")).status_code == 403


async def test_admin_can_turn_two_factor_off(anon_client: AsyncClient, db: Database) -> None:
    admin = (await _register(anon_client, "root@example.com"))["access_token"]
    await _make_admin(db, "root@example.com")
    user = await _register(anon_client, "lost@example.com")
    await _turn_on(anon_client, user["access_token"])
    url = f"/v1/admin/users/{user['user']['id']}"
    r = await anon_client.patch(url, json={"two_factor_enabled": True}, headers=_bearer(admin))
    assert r.status_code == 422
    r = await anon_client.patch(url, json={"two_factor_enabled": False}, headers=_bearer(admin))
    assert r.status_code == 200 and r.json()["two_factor_enabled"] is False
    assert (await _login(anon_client, "lost@example.com")).status_code == 200


async def test_unlock_user_command(
    anon_client: AsyncClient, db: Database, settings: Settings
) -> None:
    from cv_agent.jobs.maintenance import unlock_user

    token = (await _register(anon_client, "boss2@example.com"))["access_token"]
    await _turn_on(anon_client, token)
    assert "unlocked" in await unlock_user(settings, email="Boss2@example.com")
    assert (await _login(anon_client, "boss2@example.com")).status_code == 200


async def test_login_limit_ignores_headers(anon_client: AsyncClient) -> None:
    ratelimit.configure("", "3/minute")
    ratelimit.limiter.reset()
    try:
        codes = [
            (
                await anon_client.post(
                    "/auth/login",
                    json={"email": "x@example.com", "password": "y"},
                    headers={"Authorization": f"Bearer {i}"},
                )
            ).status_code
            for i in range(4)
        ]
        assert codes == [401, 401, 401, 429]
    finally:
        ratelimit.configure("", "")
        ratelimit.limiter.reset()


async def test_security_headers(anon_client: AsyncClient) -> None:
    page = await anon_client.get("/login.html")
    assert page.headers["x-frame-options"] == "DENY"
    assert page.headers["x-content-type-options"] == "nosniff"
    assert "default-src 'self'" in page.headers["content-security-policy"]
    api = await anon_client.get("/v1/meta")
    assert api.headers["cache-control"] == "no-store"
    assert "content-security-policy" not in (await anon_client.get("/docs")).headers


def test_example_api_key_is_ignored() -> None:
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None, api_keys="change-me,real-key", database_url="postgresql://x"
    )
    assert settings.api_key_list == ["real-key"]
