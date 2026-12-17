from datetime import datetime
from typing import Any

import httpx
from fastapi import FastAPI

from santa.core.queries import find_user_by_reference

CONFIG_KEYS = (
    "donations_start",
    "deadline",
    "reveal_at",
    "draw_at",
    "prize_fund_share",
    "goal_minor",
    "min_donation_minor",
)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def register(
    client: httpx.AsyncClient,
    nickname: str,
    email: str | None = None,
    phone: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"nickname": nickname}
    if email is not None:
        payload["email"] = email
    if phone is not None:
        payload["phone"] = phone
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201, response.text
    client.cookies.clear()
    return response.json()


async def login(
    client: httpx.AsyncClient,
    email: str | None = None,
    phone: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if email is not None:
        payload["email"] = email
    if phone is not None:
        payload["phone"] = phone
    response = await client.post("/api/v1/auth/login", json=payload)
    assert response.status_code == 200, response.text
    client.cookies.clear()
    return response.json()


async def promote_admin(app: FastAPI, contact: str) -> None:
    async with app.state.ctx.session_factory() as session:
        user = await find_user_by_reference(session, contact)
        assert user is not None
        user.is_admin = True
        await session.commit()


async def admin_headers(client: httpx.AsyncClient, app: FastAPI) -> dict[str, str]:
    login_response = await client.post("/api/v1/auth/login", json={"email": "admin@santa.local"})
    client.cookies.clear()
    if login_response.status_code != 200:
        user = await register(client, "Boss", "admin@santa.local")
        await promote_admin(app, "admin@santa.local")
        return bearer(user["session_token"])
    token = login_response.json()["session_token"]
    await promote_admin(app, "admin@santa.local")
    return bearer(token)


async def donate(
    client: httpx.AsyncClient,
    token: str,
    amount_minor: int,
    message: str = "",
    outcome: str = "success",
) -> dict[str, Any]:
    created = await client.post(
        "/api/v1/donations",
        json={"amount_minor": amount_minor, "message": message, "outcome": outcome},
        headers=bearer(token),
    )
    assert created.status_code == 201, created.text
    confirmed = await client.post(
        f"/api/v1/payments/{created.json()['payment_id']}/confirm",
        headers=bearer(token),
    )
    assert confirmed.status_code == 200, confirmed.text
    return confirmed.json()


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
