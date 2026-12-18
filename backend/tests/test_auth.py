import re
from datetime import timedelta

import httpx
import pytest
from conftest import build_settings, reset_schema
from fastapi import FastAPI
from sqlalchemy import select
from support import SENT_CODES, bearer, latest_code, login, register

from santa.core.time import utcnow
from santa.main import create_app
from santa.models import AuditLog, AuthChallenge, AuthSession, User
from santa.modules.accounts.service import AccountService


@pytest.mark.asyncio
async def test_register_issues_code_and_verify_creates_session(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "Katyusha", "email": "katya@example.com"},
    )
    assert response.status_code == 202
    body = response.json()
    assert body == {"status": "code_sent"}
    assert "santa_session" not in client.cookies
    assert (await client.get("/api/v1/me")).status_code == 401
    verified = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "katya@example.com", "code": latest_code("katya@example.com")},
    )
    assert verified.status_code == 200
    verified_body = verified.json()
    assert re.match(r"^Santa #\d+$", verified_body["user"]["public_id"])
    assert verified_body["user"]["nickname"] == "Katyusha"
    assert "session_token" not in verified_body
    cookies = verified.headers.get_list("set-cookie")
    session_cookie = next(cookie for cookie in cookies if cookie.startswith("santa_session="))
    csrf_cookie = next(cookie for cookie in cookies if cookie.startswith("santa_csrf="))
    assert "httponly" in session_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()
    assert "samesite=lax" in session_cookie.lower()


@pytest.mark.asyncio
async def test_register_existing_contact_is_indistinguishable(app: FastAPI, client: httpx.AsyncClient) -> None:
    await register(client, "DmitryFX", "dmitry@example.com")
    existing = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "Another", "email": "DMITRY@example.com"},
    )
    fresh = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "Another", "email": "fresh@example.com"},
    )
    assert existing.status_code == fresh.status_code == 202
    assert existing.json() == fresh.json() == {"status": "code_sent"}
    assert existing.headers.get_list("set-cookie") == fresh.headers.get_list("set-cookie") == []
    assert len(SENT_CODES["dmitry@example.com"]) == 1
    async with app.state.ctx.session_factory() as session:
        user_count = await session.scalar(select(User.id).where(User.email == "dmitry@example.com"))
        assert user_count is not None
    duplicate_nickname = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "DmitryFX", "phone": "+79990001122"},
    )
    assert duplicate_nickname.status_code == 409
    assert duplicate_nickname.json()["error"]["code"] == "nickname_taken"


@pytest.mark.asyncio
async def test_login_responses_are_indistinguishable(client: httpx.AsyncClient) -> None:
    await register(client, "AlexGame", "alex@example.com", "+79991234567")
    existing = await client.post("/api/v1/auth/login", json={"email": "ALEX@example.com"})
    missing = await client.post("/api/v1/auth/login", json={"email": "nobody@example.com"})
    assert existing.status_code == missing.status_code == 202
    assert existing.json() == missing.json() == {"status": "code_sent"}
    assert existing.headers.get_list("set-cookie") == missing.headers.get_list("set-cookie") == []
    assert "nobody@example.com" not in SENT_CODES
    by_phone = await login(client, phone="+7 999 123-45-67")
    assert by_phone["user"]["nickname"] == "AlexGame"


@pytest.mark.asyncio
async def test_login_does_not_create_session_without_verify(client: httpx.AsyncClient) -> None:
    await register(client, "NoSession", "nosession@example.com")
    login_response = await client.post("/api/v1/auth/login", json={"email": "nosession@example.com"})
    assert login_response.status_code == 202
    assert "santa_session" not in client.cookies
    me = await client.get("/api/v1/me")
    assert me.status_code == 401


@pytest.mark.asyncio
async def test_verify_rejects_wrong_expired_exhausted_and_reused_code(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    await client.post(
        "/api/v1/auth/register",
        json={"nickname": "OtpUser", "email": "otp@example.com"},
    )
    wrong_code = "000000" if latest_code("otp@example.com") != "000000" else "111111"
    wrong = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "otp@example.com", "code": wrong_code},
    )
    assert wrong.status_code == 400
    assert wrong.json()["error"]["code"] == "invalid_code"
    async with app.state.ctx.session_factory() as session:
        challenge = await session.scalar(
            select(AuthChallenge).where(AuthChallenge.contact == "otp@example.com").order_by(AuthChallenge.id.desc())
        )
        assert challenge is not None
        challenge.expires_at = utcnow() - timedelta(seconds=1)
        await session.commit()
    expired = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "otp@example.com", "code": latest_code("otp@example.com")},
    )
    assert expired.status_code == 400
    assert expired.json()["error"]["code"] == "invalid_code"
    await client.post("/api/v1/auth/login", json={"email": "otp@example.com"})
    code = latest_code("otp@example.com")
    for _ in range(5):
        response = await client.post(
            "/api/v1/auth/verify",
            json={"contact": "otp@example.com", "code": "000000" if code != "000000" else "111111"},
        )
        assert response.status_code == 400
    exhausted = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "otp@example.com", "code": code},
    )
    assert exhausted.status_code == 400
    assert exhausted.json()["error"]["code"] == "invalid_code"
    await client.post("/api/v1/auth/login", json={"email": "otp@example.com"})
    fresh_code = latest_code("otp@example.com")
    first = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "otp@example.com", "code": fresh_code},
    )
    assert first.status_code == 200
    reused = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "otp@example.com", "code": fresh_code},
    )
    assert reused.status_code == 400
    assert reused.json()["error"]["code"] == "invalid_code"


@pytest.mark.asyncio
async def test_unverified_contact_does_not_get_admin_role(app: FastAPI, client: httpx.AsyncClient) -> None:
    await client.post(
        "/api/v1/auth/register",
        json={"nickname": "AlmostAdmin", "email": "boss@example.com"},
    )
    service = AccountService(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        await service.ensure_admins(session, ["boss@example.com"])
        await session.commit()
        user = await session.scalar(select(User).where(User.email == "boss@example.com"))
        assert user is not None
        assert user.contact_verified_at is None
        assert user.is_admin is False
    verified = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "boss@example.com", "code": latest_code("boss@example.com")},
    )
    assert verified.status_code == 200
    assert verified.json()["user"]["is_admin"] is True


@pytest.mark.asyncio
async def test_ensure_admins_demotes_unverified_and_unlisted_users(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    await register(client, "DemoteMe", "demote@example.com")
    service = AccountService(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        verified = await session.scalar(select(User).where(User.email == "demote@example.com"))
        assert verified is not None
        verified.is_admin = True
        unverified = User(
            public_id="Santa #777",
            nickname="Unverified",
            email="unverified@example.com",
            avatar_seed="seed",
            is_admin=True,
            contact_verified_at=None,
        )
        session.add(unverified)
        await session.commit()
        await service.ensure_admins(session, ["boss@example.com", "unverified@example.com"])
        await session.commit()
        await session.refresh(verified)
        await session.refresh(unverified)
        assert verified.is_admin is False
        assert unverified.is_admin is False


@pytest.mark.asyncio
async def test_otp_resend_pause_keeps_code_and_invalidates_previous(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    app.state.ctx.settings.otp_resend_seconds = 60
    first = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "ResendUser", "email": "resend@example.com"},
    )
    assert first.status_code == 202
    assert len(SENT_CODES["resend@example.com"]) == 1
    again = await client.post("/api/v1/auth/login", json={"email": "resend@example.com"})
    assert again.status_code == 202
    assert again.json() == {"status": "code_sent"}
    assert len(SENT_CODES["resend@example.com"]) == 1
    async with app.state.ctx.session_factory() as session:
        challenge = await session.scalar(
            select(AuthChallenge).where(AuthChallenge.contact == "resend@example.com").order_by(AuthChallenge.id.desc())
        )
        assert challenge is not None
        challenge.created_at = utcnow() - timedelta(seconds=61)
        await session.commit()
    refreshed = await client.post("/api/v1/auth/login", json={"email": "resend@example.com"})
    assert refreshed.status_code == 202
    assert len(SENT_CODES["resend@example.com"]) == 2
    async with app.state.ctx.session_factory() as session:
        active = list(
            await session.scalars(
                select(AuthChallenge).where(
                    AuthChallenge.contact == "resend@example.com",
                    AuthChallenge.consumed_at.is_(None),
                )
            )
        )
        assert len(active) == 1
    verified = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "resend@example.com", "code": latest_code("resend@example.com")},
    )
    assert verified.status_code == 200


@pytest.mark.asyncio
async def test_otp_attempts_use_settings_limit(app: FastAPI, client: httpx.AsyncClient) -> None:
    app.state.ctx.settings.otp_max_attempts = 2
    await client.post(
        "/api/v1/auth/register",
        json={"nickname": "ShortLimit", "email": "shortlimit@example.com"},
    )
    code = latest_code("shortlimit@example.com")
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(2):
        response = await client.post(
            "/api/v1/auth/verify",
            json={"contact": "shortlimit@example.com", "code": wrong},
        )
        assert response.status_code == 400
    exhausted = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "shortlimit@example.com", "code": code},
    )
    assert exhausted.status_code == 400
    assert exhausted.json()["error"]["code"] == "invalid_code"


@pytest.mark.asyncio
async def test_otp_code_is_not_written_to_audit_log(app: FastAPI, client: httpx.AsyncClient) -> None:
    await register(client, "AuditOtp", "audit-otp@example.com")
    code = latest_code("audit-otp@example.com")
    async with app.state.ctx.session_factory() as session:
        challenge = await session.scalar(
            select(AuthChallenge)
            .where(AuthChallenge.contact == "audit-otp@example.com")
            .order_by(AuthChallenge.id.desc())
        )
        assert challenge is not None
        stored_hash = challenge.code_hash
        entries = list(await session.scalars(select(AuditLog)))
        assert entries
        serialized = " ".join(
            f"{entry.action} {entry.entity_type} {entry.entity_id} {entry.payload}" for entry in entries
        )
        assert code not in serialized
        assert stored_hash not in serialized


@pytest.mark.asyncio
async def test_dev_code_endpoint_returns_last_code(client: httpx.AsyncClient) -> None:
    await client.post(
        "/api/v1/auth/register",
        json={"nickname": "DevCodeUser", "email": "devcode@example.com"},
    )
    response = await client.get("/api/v1/auth/dev/code", params={"contact": "devcode@example.com"})
    assert response.status_code == 200
    assert response.json() == {"contact": "devcode@example.com", "code": latest_code("devcode@example.com")}


@pytest.mark.asyncio
async def test_dev_code_endpoint_is_absent_in_prod() -> None:
    settings = build_settings()
    settings.env = "prod"
    await reset_schema(settings)
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
            response = await http_client.get(
                "/api/v1/auth/dev/code",
                params={"contact": "nobody@example.com"},
            )
            assert response.status_code == 404


@pytest.mark.asyncio
async def test_register_validation_errors(client: httpx.AsyncClient) -> None:
    without_contact = await client.post("/api/v1/auth/register", json={"nickname": "NoContact"})
    assert without_contact.status_code == 422
    assert without_contact.json()["error"]["code"] == "validation_failed"
    bad_email = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "BadEmail", "email": "not-an-email"},
    )
    assert bad_email.status_code == 422
    bad_phone = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "BadPhone", "phone": "abc"},
    )
    assert bad_phone.status_code == 422


@pytest.mark.asyncio
async def test_me_requires_session_and_returns_profile(client: httpx.AsyncClient) -> None:
    anonymous = await client.get("/api/v1/me")
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "unauthorized"
    registered = await register(client, "DenisAI", "denis@example.com")
    me = await client.get("/api/v1/me", headers=bearer(registered["session_token"]))
    assert me.status_code == 200
    body = me.json()
    assert body["nickname"] == "DenisAI"
    assert body["is_admin"] is False
    assert body["level"]["number"] == 1
    assert body["level"]["personal_mult"] == 1.0
    assert body["points"] == 0.0
    assert body["tickets"] == 0.0
    assert body["totals"] == {"donated_minor": 0, "gifts_sent": 0, "gifts_received": 0}
    assert "chance" in body and "next_level_points" in body


@pytest.mark.asyncio
async def test_logout_revokes_session(client: httpx.AsyncClient) -> None:
    registered = await register(client, "DevMax", "devmax@example.com")
    headers = bearer(registered["session_token"])
    logout = await client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204
    after = await client.get("/api/v1/me", headers=headers)
    assert after.status_code == 401


@pytest.mark.asyncio
async def test_csrf_double_submit_for_cookie_session(client: httpx.AsyncClient) -> None:
    await register(client, "CookieUser", "cookie@example.com", keep_cookies=True)
    csrf = client.cookies.get("santa_csrf")
    assert csrf
    without_header = await client.post("/api/v1/auth/logout")
    assert without_header.status_code == 403
    assert without_header.json()["error"]["code"] == "csrf_failed"
    with_header = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert with_header.status_code == 204
    after = await client.get("/api/v1/me")
    assert after.status_code == 401


@pytest.mark.asyncio
async def test_cookie_session_allows_reads(client: httpx.AsyncClient) -> None:
    await register(client, "ReadUser", "read@example.com", keep_cookies=True)
    me = await client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["nickname"] == "ReadUser"


@pytest.mark.asyncio
async def test_prod_without_contact_sender_rejects_code_request() -> None:
    settings = build_settings()
    settings.env = "prod"
    settings.contact_sender_url = None
    await reset_schema(settings)
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
            response = await http_client.post(
                "/api/v1/auth/register",
                json={"nickname": "ProdUser", "email": "prod@example.com"},
            )
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "contact_sender_unavailable"


@pytest.mark.asyncio
async def test_auth_responses_never_expose_session_token(client: httpx.AsyncClient) -> None:
    register_response = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "NoToken", "email": "notoken@example.com"},
    )
    assert register_response.status_code == 202
    assert "session_token" not in register_response.text
    login_response = await client.post("/api/v1/auth/login", json={"email": "notoken@example.com"})
    assert login_response.status_code == 202
    assert "session_token" not in login_response.text
    verify_response = await client.post(
        "/api/v1/auth/verify",
        json={"contact": "notoken@example.com", "code": latest_code("notoken@example.com")},
    )
    assert verify_response.status_code == 200
    assert "session_token" not in verify_response.text
    me_response = await client.get("/api/v1/me")
    assert me_response.status_code == 200
    assert "session_token" not in me_response.text


@pytest.mark.asyncio
async def test_cleanup_expired_auth_keeps_active_rows_and_is_idempotent(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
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
            created_at=now - timedelta(days=2),
            expires_at=now - timedelta(seconds=1),
        )
        active_session = AuthSession(
            user_id=user.id,
            token_hash="active-token-hash",
            csrf_token="csrf",
            created_at=now,
            expires_at=now + timedelta(days=1),
        )
        expired_challenge = AuthChallenge(
            contact="cleanup@example.com",
            code_hash="expired",
            expires_at=now - timedelta(seconds=1),
            created_at=now - timedelta(hours=1),
        )
        active_challenge = AuthChallenge(
            contact="cleanup@example.com",
            code_hash="active",
            expires_at=now + timedelta(minutes=5),
            created_at=now,
        )
        session.add_all([expired_session, active_session, expired_challenge, active_challenge])
        await session.commit()
        expired_challenge_id = expired_challenge.id
        active_challenge_id = active_challenge.id
    app.state.ctx.settings.auth_cleanup_interval_seconds = 0
    for task in app.state.ctx.tasks:
        await task(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        expired = await session.scalar(select(AuthSession).where(AuthSession.token_hash == "expired-token-hash"))
        active = await session.scalar(select(AuthSession).where(AuthSession.token_hash == "active-token-hash"))
        assert expired is None
        assert active is not None
        assert await session.get(AuthChallenge, expired_challenge_id) is None
        assert await session.get(AuthChallenge, active_challenge_id) is not None
        service = AccountService(app.state.ctx)
        assert await service.cleanup_expired_auth(session) == 0
