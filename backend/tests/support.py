from datetime import datetime
from typing import Any
from uuid import uuid4

import httpx
from fastapi import FastAPI
from sqlalchemy import select

from santa.core.queries import find_user_by_reference
from santa.models import User

CONFIG_KEYS = (
    "donations_start",
    "deadline",
    "reveal_at",
    "draw_at",
    "prize_fund_share",
    "goal_minor",
    "min_donation_minor",
)
PASSWORD = "password123"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def app_of(client: httpx.AsyncClient) -> FastAPI:
    transport = client._transport
    assert isinstance(transport, httpx.ASGITransport)
    return transport.app


async def register(
    client: httpx.AsyncClient,
    nickname: str,
    email: str | None = None,
    phone: str | None = None,
    *,
    keep_cookies: bool = False,
    password: str = PASSWORD,
) -> dict[str, Any]:
    if email is None:
        if phone is not None:
            email = f"{phone.lstrip('+')}@phone.local"
        else:
            raise AssertionError("Нужен email")
    response = await client.post(
        "/api/v1/auth/register",
        json={"nickname": nickname, "email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    assert "session_token" not in response.json()
    session_token = response.cookies.get("santa_session")
    assert session_token
    if not keep_cookies:
        client.cookies.clear()
    return {"user": response.json()["user"], "session_token": session_token}


async def login(
    client: httpx.AsyncClient,
    email: str | None = None,
    phone: str | None = None,
    *,
    keep_cookies: bool = False,
    password: str = PASSWORD,
) -> dict[str, Any]:
    if email is None and phone is not None:
        email = f"{phone.lstrip('+')}@phone.local"
    assert email is not None
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    session_token = response.cookies.get("santa_session")
    assert session_token
    if not keep_cookies:
        client.cookies.clear()
    return {"user": response.json()["user"], "session_token": session_token}


async def promote_admin(app: FastAPI, contact: str) -> None:
    async with app.state.ctx.session_factory() as session:
        user = await find_user_by_reference(session, contact)
        assert user is not None
        user.is_admin = True
        await session.commit()


async def admin_headers(client: httpx.AsyncClient, app: FastAPI) -> dict[str, str]:
    user = await register(client, "Boss", "boss@example.com")
    await promote_admin(app, "boss@example.com")
    return bearer(user["session_token"])


async def create_donation(
    client: httpx.AsyncClient,
    token: str,
    amount_minor: int,
    message: str = "",
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    headers = {**bearer(token), "Idempotency-Key": idempotency_key or str(uuid4())}
    response = await client.post(
        "/api/v1/donations",
        json={"amount_minor": amount_minor, "message": message},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def donate(
    client: httpx.AsyncClient,
    token: str,
    amount_minor: int,
    message: str = "",
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    created = await create_donation(client, token, amount_minor, message, idempotency_key)
    status = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert status.status_code == 200, status.text
    return status.json()


async def update_config(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    **fields: datetime | float | int,
) -> dict[str, Any]:
    current = (await client.get("/api/v1/admin/config", headers=headers)).json()
    payload: dict[str, Any] = {key: current[key] for key in CONFIG_KEYS}
    for key, value in fields.items():
        payload[key] = value.isoformat() if isinstance(value, datetime) else value
    response = await client.put("/api/v1/admin/config", json=payload, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def user_by_email(app: FastAPI, email: str) -> User:
    async with app.state.ctx.session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        assert user is not None
        return user
