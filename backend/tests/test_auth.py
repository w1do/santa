from datetime import timedelta

import httpx
import pytest
from conftest import create_test_app
from fastapi import FastAPI
from sqlalchemy import func, select
from support import PASSWORD, bearer, login, register

from santa.core.security import hash_token
from santa.core.session_cache import CmsSessionCache
from santa.core.time import utcnow
from santa.models import AuthSession, User
from santa.modules.accounts.service import AccountService


@pytest.mark.asyncio
async def test_register_creates_local_user_and_session_cookies(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "Katyusha", "email": "katya@example.com", "password": PASSWORD},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["nickname"] == "Katyusha"
    assert body["user"]["public_id"].startswith("Santa #")
    assert "session_token" not in body
    cookies = response.headers.get_list("set-cookie")
    session_cookie = next(cookie for cookie in cookies if cookie.startswith("santa_session="))
    csrf_cookie = next(cookie for cookie in cookies if cookie.startswith("santa_csrf="))
    assert "httponly" in session_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()
    assert "samesite=lax" in session_cookie.lower()
    me = await client.get("/api/v1/me", headers=bearer(str(response.cookies.get("santa_session"))))
    assert me.status_code == 200
    assert me.json()["nickname"] == "Katyusha"


@pytest.mark.asyncio
async def test_login_and_logout(client: httpx.AsyncClient) -> None:
    created = await register(client, "DevMax", "devmax@example.com")
    logged = await login(client, email="DEVSMAX@example.com".replace("SMAX", "MAX"), password=PASSWORD)
    assert logged["user"]["id"] == created["user"]["id"]
    headers = bearer(str(logged["session_token"]))
    cms = client._transport.app.state.ctx.cms
    logout = await client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204
    assert cms.logout_calls
    after = await client.get("/api/v1/me", headers=headers)
    assert after.status_code == 401


@pytest.mark.asyncio
async def test_login_rejects_wrong_password_and_unknown_email(client: httpx.AsyncClient) -> None:
    await register(client, "AlexGame", "alex@example.com")
    wrong = await client.post("/api/v1/auth/login", json={"email": "alex@example.com", "password": "wrong-pass"})
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "invalid_credentials"
    unknown = await client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    assert unknown.status_code == 401
    assert unknown.json()["error"]["code"] == "invalid_credentials"


@pytest.mark.asyncio
async def test_register_duplicate_email_and_nickname(client: httpx.AsyncClient) -> None:
    await register(client, "DmitryFX", "dmitry@example.com")
    duplicate_email = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "Another", "email": "DMITRY@example.com", "password": PASSWORD},
    )
    assert duplicate_email.status_code == 409
    assert duplicate_email.json()["error"]["code"] == "email_taken"
    duplicate_nickname = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "DmitryFX", "email": "other@example.com", "password": PASSWORD},
    )
    assert duplicate_nickname.status_code == 409
    assert duplicate_nickname.json()["error"]["code"] == "nickname_taken"


@pytest.mark.asyncio
async def test_register_validation_errors(client: httpx.AsyncClient) -> None:
    missing = await client.post("/api/v1/auth/register", json={"nickname": "NoPass", "email": "no@example.com"})
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "validation_failed"
    short_password = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "ShortPass", "email": "short@example.com", "password": "1234567"},
    )
    assert short_password.status_code == 422
    bad_email = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "BadEmail", "email": "not-an-email", "password": PASSWORD},
    )
    assert bad_email.status_code == 422
    bad_nickname = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "bad nick", "email": "nick@example.com", "password": PASSWORD},
    )
    assert bad_nickname.status_code == 422
    missing_login_password = await client.post("/api/v1/auth/login", json={"email": "x@example.com"})
    assert missing_login_password.status_code == 422


@pytest.mark.asyncio
async def test_cms_401_invalidates_santa_session(app: FastAPI, client: httpx.AsyncClient) -> None:
    app.state.ctx.cms_session_cache = CmsSessionCache(0)
    registered = await register(client, "ExpiredToken", "expired@example.com")
    headers = bearer(str(registered["session_token"]))
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 200
    app.state.ctx.cms.expire_tokens("expired@example.com")
    expired = await client.get("/api/v1/me", headers=headers)
    assert expired.status_code == 401
    assert expired.json()["error"]["code"] == "unauthorized"
    async with app.state.ctx.session_factory() as session:
        sessions = await session.scalar(select(func.count(AuthSession.id)))
        assert sessions == 0
    relogin = await login(client, email="expired@example.com", password=PASSWORD)
    assert relogin["session_token"]


@pytest.mark.asyncio
async def test_blocked_in_cms_returns_403(app: FastAPI, client: httpx.AsyncClient) -> None:
    registered = await register(client, "BlockedCms", "blocked-cms@example.com")
    headers = bearer(str(registered["session_token"]))
    app.state.ctx.cms.block("blocked-cms@example.com")
    me = await client.get("/api/v1/me", headers=headers)
    assert me.status_code == 403
    assert me.json()["error"]["code"] == "user_blocked"
    blocked_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "blocked-cms@example.com", "password": PASSWORD},
    )
    assert blocked_login.status_code == 403


@pytest.mark.asyncio
async def test_cms_rate_limit_returns_429(app: FastAPI, client: httpx.AsyncClient) -> None:
    await register(client, "RateUser", "rate@example.com")
    app.state.ctx.cms.fail_login_times = 1
    limited = await client.post("/api/v1/auth/login", json={"email": "rate@example.com", "password": PASSWORD})
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "too_many_attempts"
    app.state.ctx.cms.fail_register_times = 1
    registered = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "RateTwo", "email": "rate2@example.com", "password": PASSWORD},
    )
    assert registered.status_code == 429
    assert registered.json()["error"]["code"] == "too_many_attempts"


@pytest.mark.asyncio
async def test_admin_role_follows_admin_contacts(app: FastAPI, client: httpx.AsyncClient) -> None:
    boss = await register(client, "Boss", "boss@example.com")
    other = await register(client, "Other", "other@example.com")
    assert boss["user"]["is_admin"] is True
    assert other["user"]["is_admin"] is False
    service = AccountService(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        await service.ensure_admins(session, ["other@example.com"])
        await session.commit()
    async with app.state.ctx.session_factory() as session:
        boss_row = await session.scalar(select(User).where(User.email == "boss@example.com"))
        other_row = await session.scalar(select(User).where(User.email == "other@example.com"))
        assert boss_row is not None and other_row is not None
        assert boss_row.is_admin is False
        assert other_row.is_admin is True
    async with app.state.ctx.session_factory() as session:
        await service.ensure_admins(session, ["   "])
        await session.commit()
        admins = await session.scalar(select(func.count(User.id)).where(User.is_admin.is_(True)))
        assert admins == 0


@pytest.mark.asyncio
async def test_removed_otp_endpoints_are_absent(client: httpx.AsyncClient) -> None:
    verify = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "x@example.com", "code": "123456"},
    )
    assert verify.status_code == 404
    dev_code = await client.get("/api/v1/auth/dev/code", params={"contact": "x@example.com"})
    assert dev_code.status_code == 404


@pytest.mark.asyncio
async def test_cleanup_expired_sessions_keeps_active_rows(app: FastAPI, client: httpx.AsyncClient) -> None:
    registered = await register(client, "CleanupUser", "cleanup@example.com")
    assert registered["session_token"]
    now = utcnow()
    async with app.state.ctx.session_factory() as session:
        user = await session.scalar(select(User).where(User.email == "cleanup@example.com"))
        assert user is not None
        expired_session = AuthSession(
            user_id=user.id,
            token_hash="expired-token-hash",
            csrf_token="csrf",
            cms_token_encrypted="expired",
            created_at=now - timedelta(days=2),
            expires_at=now - timedelta(seconds=1),
        )
        active_session = AuthSession(
            user_id=user.id,
            token_hash="active-token-hash",
            csrf_token="csrf",
            cms_token_encrypted="active",
            created_at=now,
            expires_at=now + timedelta(days=1),
        )
        session.add_all([expired_session, active_session])
        await session.commit()
    app.state.ctx.settings.auth_cleanup_interval_seconds = 0
    for task in app.state.ctx.tasks:
        await task(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        expired = await session.scalar(select(AuthSession).where(AuthSession.token_hash == "expired-token-hash"))
        active = await session.scalar(select(AuthSession).where(AuthSession.token_hash == "active-token-hash"))
        assert expired is None
        assert active is not None
        service = AccountService(app.state.ctx)
        assert await service.cleanup_expired_auth(session) == 0


@pytest.mark.asyncio
async def test_cookie_session_requires_csrf_for_mutation(client: httpx.AsyncClient) -> None:
    await register(client, "CookieUser", "cookie@example.com", keep_cookies=True)
    csrf = client.cookies.get("santa_csrf")
    assert csrf
    without_header = await client.post("/api/v1/auth/logout")
    assert without_header.status_code == 403
    assert without_header.json()["error"]["code"] == "csrf_failed"
    with_header = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert with_header.status_code == 204
    assert (await client.get("/api/v1/me")).status_code == 401


@pytest.mark.asyncio
async def test_cookie_session_allows_reads(client: httpx.AsyncClient) -> None:
    await register(client, "ReadUser", "read@example.com", keep_cookies=True)
    me = await client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["nickname"] == "ReadUser"


@pytest.mark.asyncio
async def test_cms_session_cache_skips_repeated_me_and_resets_on_logout(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    registered = await register(client, "CachedUser", "cached@example.com")
    token = str(registered["session_token"])
    headers = bearer(token)
    cms = app.state.ctx.cms
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 200
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 200
    assert cms.me_calls == 1
    logout = await client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204
    assert app.state.ctx.cms_session_cache.get(hash_token(token)) is None
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 401
    assert cms.me_calls == 1


@pytest.mark.asyncio
async def test_cms_session_cache_can_be_disabled_and_401_resets(app: FastAPI, client: httpx.AsyncClient) -> None:
    app.state.ctx.settings.cms_session_cache_seconds = 0
    app.state.ctx.cms_session_cache = CmsSessionCache(0)
    registered = await register(client, "NoCacheUser", "nocache@example.com")
    token = str(registered["session_token"])
    headers = bearer(token)
    cms = app.state.ctx.cms
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 200
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 200
    assert cms.me_calls == 2
    cms.expire_tokens("nocache@example.com")
    assert (await client.get("/api/v1/me", headers=headers)).status_code == 401
    assert cms.me_calls == 3


@pytest.mark.asyncio
async def test_prod_app_without_cms_returns_503() -> None:
    from conftest import build_settings, reset_schema
    from fakes import FakeCmsClient

    settings = build_settings()
    settings.env = "prod"
    settings.cms_api = None
    await reset_schema(settings)
    application = create_test_app(settings, FakeCmsClient())
    application.state.ctx.cms = __import__("santa.modules.cms.client", fromlist=["NullCmsClient"]).NullCmsClient()
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
            response = await http_client.post(
                "/api/v1/auth/register",
                json={"nickname": "ProdUser", "email": "prod@example.com", "password": PASSWORD},
            )
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "cms_unavailable"
