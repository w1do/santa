from datetime import timedelta

import httpx
import pytest
from conftest import PASSWORD
from fastapi import FastAPI
from sqlalchemy import select
from support import login, register

from santa.core.errors import AppError
from santa.core.time import utcnow
from santa.models import AuthSession, User
from santa.modules.accounts.service import AccountService
from santa.modules.cms.client import CmsUnavailableError, CmsValidationError


@pytest.mark.asyncio
async def test_account_service_rejects_invalid_input_and_missing_session(app: FastAPI) -> None:
    service = AccountService(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        with pytest.raises(AppError) as bad_nickname:
            await service.register(session, "bad nick", "badexample@example.com", PASSWORD)
        assert bad_nickname.value.code == "validation_failed"
        with pytest.raises(AppError) as bad_password:
            await service.register(session, "Valid", "valid@example.com", "short")
        assert bad_password.value.code == "validation_failed"
        with pytest.raises(AppError) as no_login:
            await service.login(session, "user@example.com", "")
        assert no_login.value.code == "validation_failed"
        with pytest.raises(AppError) as missing_session:
            await service.logout(session, "missing-token")
        assert missing_session.value.code == "not_found"


@pytest.mark.asyncio
async def test_register_maps_cms_validation_error(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms

    async def failing_register(email: str, password: str, name: str | None = None) -> object:
        raise CmsValidationError("invalid", {"name": ["too long"]})

    cms.register = failing_register  # type: ignore[method-assign]
    response = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "Valid", "email": "valid@example.com", "password": PASSWORD},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_failed"


@pytest.mark.asyncio
async def test_register_reports_cms_unavailable(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms

    async def failing_register(email: str, password: str, name: str | None = None) -> object:
        raise CmsUnavailableError()

    cms.register = failing_register  # type: ignore[method-assign]
    response = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "Valid", "email": "valid@example.com", "password": PASSWORD},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "cms_unavailable"


@pytest.mark.asyncio
async def test_login_creates_local_user_for_cms_account(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    await cms.register("external@example.com", PASSWORD, "External")
    logged = await login(client, email="external@example.com", password=PASSWORD)
    assert logged["user"]["nickname"] == "External"
    async with app.state.ctx.session_factory() as session:
        user = await session.scalar(select(User).where(User.email == "external@example.com"))
        assert user is not None
        assert user.cms_user_id is not None


@pytest.mark.asyncio
async def test_login_fallback_nickname_is_unique(app: FastAPI, client: httpx.AsyncClient) -> None:
    await register(client, "Taken", "taken@example.com")
    cms = app.state.ctx.cms
    await cms.register("second@example.com", PASSWORD, "Taken")
    logged = await login(client, email="second@example.com", password=PASSWORD)
    assert logged["user"]["nickname"] != "Taken"


@pytest.mark.asyncio
async def test_logout_is_best_effort_when_cms_logout_fails(app: FastAPI, client: httpx.AsyncClient) -> None:
    registered = await register(client, "BestEffort", "best-effort@example.com")
    cms = app.state.ctx.cms

    async def failing_logout(token: str) -> None:
        raise CmsUnavailableError()

    cms.logout = failing_logout  # type: ignore[method-assign]
    headers = {"Authorization": f"Bearer {registered['session_token']}"}
    response = await client.post("/api/v1/auth/logout", headers=headers)
    assert response.status_code == 204
    async with app.state.ctx.session_factory() as session:
        count = len(list(await session.scalars(select(AuthSession))))
        assert count == 0


@pytest.mark.asyncio
async def test_legacy_local_user_is_linked_by_email(app: FastAPI, client: httpx.AsyncClient) -> None:
    async with app.state.ctx.session_factory() as session:
        session.add(
            User(
                public_id="Santa #500",
                nickname="Legacy",
                email="legacy@example.com",
                cms_user_id=None,
                avatar_seed="seed",
            )
        )
        await session.commit()
    cms = app.state.ctx.cms
    await cms.register("legacy@example.com", PASSWORD, "OtherName")
    logged = await login(client, email="legacy@example.com", password=PASSWORD)
    assert logged["user"]["nickname"] == "Legacy"
    assert logged["user"]["id"] == 1


@pytest.mark.asyncio
async def test_ensure_admins_only_uses_emails(app: FastAPI) -> None:
    async with app.state.ctx.session_factory() as session:
        session.add(
            User(
                public_id="Santa #9",
                nickname="EmailAdmin",
                email="email@example.com",
                cms_user_id="9",
                avatar_seed="seed",
                is_admin=False,
            )
        )
        await session.commit()
        service = AccountService(app.state.ctx)
        await service.ensure_admins(session, ["email@example.com", "+79990001122"])
        await session.commit()
    async with app.state.ctx.session_factory() as session:
        user = await session.scalar(select(User).where(User.email == "email@example.com"))
        assert user is not None and user.is_admin is True
    async with app.state.ctx.session_factory() as session:
        service = AccountService(app.state.ctx)
        await service.ensure_admins(session, ["+79990001122"])
        await session.commit()
    async with app.state.ctx.session_factory() as session:
        user = await session.scalar(select(User).where(User.email == "email@example.com"))
        assert user is not None and user.is_admin is False


@pytest.mark.asyncio
async def test_expired_local_session_is_rejected(app: FastAPI, client: httpx.AsyncClient) -> None:
    registered = await register(client, "ExpiredLocal", "expired-local@example.com")
    async with app.state.ctx.session_factory() as session:
        row = await session.scalar(select(AuthSession))
        assert row is not None
        row.expires_at = utcnow() - timedelta(seconds=1)
        await session.commit()
    response = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {registered['session_token']}"},
    )
    assert response.status_code == 401
