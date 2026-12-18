from datetime import timedelta

import httpx
import pytest
from conftest import build_settings
from fastapi import FastAPI
from support import register

from santa.core.errors import AppError
from santa.core.time import utcnow
from santa.models import AuthChallenge, User
from santa.modules.accounts import sender as sender_module
from santa.modules.accounts.sender import HttpContactSender, LogContactSender, build_contact_sender
from santa.modules.accounts.service import AccountService, hash_otp, verify_otp


class FakeResponse:
    def __init__(self, error: httpx.HTTPError | None) -> None:
        self._error = error

    def raise_for_status(self) -> None:
        if self._error is not None:
            raise self._error


class FakeAsyncClient:
    requests: list[tuple[str, dict[str, str]]] = []
    error: httpx.HTTPError | None = None

    def __init__(self, timeout: float) -> None:
        self._timeout = timeout

    async def __aenter__(self) -> "FakeAsyncClient":
        return self

    async def __aexit__(self, *args: object) -> bool:
        return False

    async def post(self, url: str, json: dict[str, str]) -> FakeResponse:
        FakeAsyncClient.requests.append((url, json))
        return FakeResponse(FakeAsyncClient.error)


@pytest.mark.asyncio
async def test_http_contact_sender_sends_and_reports_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeAsyncClient.requests = []
    FakeAsyncClient.error = None
    monkeypatch.setattr(sender_module.httpx, "AsyncClient", FakeAsyncClient)
    contact_sender = HttpContactSender("https://sender.example/send")
    await contact_sender.send("user@example.com", "123456")
    assert FakeAsyncClient.requests == [
        ("https://sender.example/send", {"contact": "user@example.com", "code": "123456"})
    ]
    FakeAsyncClient.error = httpx.HTTPError("boom")
    with pytest.raises(AppError) as failure:
        await contact_sender.send("user@example.com", "123456")
    assert failure.value.code == "contact_sender_failed"
    assert failure.value.status_code == 502


def test_build_contact_sender_depends_on_environment() -> None:
    settings = build_settings()
    assert isinstance(build_contact_sender(settings), LogContactSender)
    settings.env = "prod"
    settings.contact_sender_url = None
    assert build_contact_sender(settings) is None
    settings.contact_sender_url = "https://sender.example/send"
    external = build_contact_sender(settings)
    assert isinstance(external, HttpContactSender)


@pytest.mark.asyncio
async def test_register_with_existing_phone_is_indistinguishable(client: httpx.AsyncClient) -> None:
    await register(client, "PhoneOwner", phone="+79990002233")
    response = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "PhoneOther", "phone": "+7 999 000-22-33"},
    )
    assert response.status_code == 202
    assert response.json() == {"status": "code_sent"}


@pytest.mark.asyncio
async def test_account_service_rejects_invalid_input_and_missing_session(app: FastAPI) -> None:
    service = AccountService(app.state.ctx)
    assert verify_otp("secret", "broken", "123456") is False
    async with app.state.ctx.session_factory() as session:
        with pytest.raises(AppError) as bad_nickname:
            await service.register(session, "bad nick", "badexample@example.com", None)
        assert bad_nickname.value.code == "validation_failed"
        with pytest.raises(AppError) as no_contact:
            await service.register(session, "NoContact", None, None)
        assert no_contact.value.code == "validation_failed"
        with pytest.raises(AppError) as no_login:
            await service.login(session, None, None)
        assert no_login.value.code == "validation_failed"
        with pytest.raises(AppError) as missing_session:
            await service.logout(session, "missing-token")
        assert missing_session.value.code == "not_found"
        await service.ensure_admins(session, ["   "])


@pytest.mark.asyncio
async def test_verify_rejects_code_without_user_and_admin_phone_is_promoted(app: FastAPI) -> None:
    service = AccountService(app.state.ctx)
    secret = app.state.ctx.settings.mcp_token
    assert secret is not None
    now = utcnow()
    code = "123456"
    async with app.state.ctx.session_factory() as session:
        session.add(
            AuthChallenge(
                contact="ghost@example.com",
                code_hash=hash_otp(secret.get_secret_value(), "salt", code),
                expires_at=now + timedelta(minutes=5),
                created_at=now,
            )
        )
        user = User(
            public_id="Santa #100",
            nickname="PhoneAdmin",
            phone="+79990001122",
            avatar_seed="seed",
            contact_verified_at=now,
        )
        session.add(user)
        await session.commit()
        with pytest.raises(AppError) as ghost:
            await service.verify(session, "ghost@example.com", code)
        assert ghost.value.code == "invalid_code"
        await service.ensure_admins(session, ["+7 999 000-11-22"])
        await session.commit()
        assert user.is_admin is True
