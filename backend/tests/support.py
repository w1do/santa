import hashlib
import hmac
import json
from datetime import datetime
from typing import Any

import httpx
from fastapi import FastAPI

from santa.core.queries import find_user_by_reference
from santa.modules.accounts.schemas import clean_email, clean_phone

CONFIG_KEYS = (
    "donations_start",
    "deadline",
    "reveal_at",
    "draw_at",
    "prize_fund_share",
    "goal_minor",
    "min_donation_minor",
)
PAYMENT_WEBHOOK_SECRET = "test-webhook-secret"
SENT_CODES: dict[str, list[str]] = {}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def latest_code(contact: str) -> str:
    codes = SENT_CODES.get(contact)
    assert codes, f"Код для {contact} не отправлен"
    return codes[-1]


def contact_of(email: str | None, phone: str | None) -> str:
    if email is not None:
        cleaned_email = clean_email(email)
        assert cleaned_email is not None
        return cleaned_email
    cleaned_phone = clean_phone(phone)
    assert cleaned_phone is not None
    return cleaned_phone


def webhook_body(payment_id: str, status: str = "succeeded", event_id: str | None = None) -> bytes:
    payload: dict[str, str] = {"payment_id": payment_id, "status": status}
    if event_id is not None:
        payload["event_id"] = event_id
    return json.dumps(payload).encode("utf-8")


def webhook_headers(body: bytes, secret: str = PAYMENT_WEBHOOK_SECRET) -> dict[str, str]:
    signature = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return {"Content-Type": "application/json", "X-Santa-Signature": signature}


async def send_webhook(
    client: httpx.AsyncClient,
    payment_id: str,
    status: str = "succeeded",
    *,
    event_id: str | None = None,
    secret: str | None = PAYMENT_WEBHOOK_SECRET,
    signature: str | None = None,
) -> httpx.Response:
    body = webhook_body(payment_id, status, event_id)
    headers = {"Content-Type": "application/json"}
    if signature is not None:
        headers["X-Santa-Signature"] = signature
    elif secret is not None:
        headers.update(webhook_headers(body, secret))
    return await client.post("/api/v1/payments/webhook", content=body, headers=headers)


async def register(
    client: httpx.AsyncClient,
    nickname: str,
    email: str | None = None,
    phone: str | None = None,
    *,
    keep_cookies: bool = False,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"nickname": nickname}
    if email is not None:
        payload["email"] = email
    if phone is not None:
        payload["phone"] = phone
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "code_sent"
    assert "session_token" not in response.json()
    contact = contact_of(email, phone)
    verified = await verify_contact(client, contact)
    session_token = verified.cookies.get("santa_session")
    assert session_token
    if not keep_cookies:
        client.cookies.clear()
    return {"user": verified.json()["user"], "session_token": session_token}


async def login(
    client: httpx.AsyncClient,
    email: str | None = None,
    phone: str | None = None,
    *,
    keep_cookies: bool = False,
) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    if email is not None:
        payload["email"] = email
    if phone is not None:
        payload["phone"] = phone
    contact = contact_of(email, phone)
    response = await client.post("/api/v1/auth/login", json=payload)
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "code_sent"
    verified = await verify_contact(client, contact)
    session_token = verified.cookies.get("santa_session")
    assert session_token
    if not keep_cookies:
        client.cookies.clear()
    return {"user": verified.json()["user"], "session_token": session_token}


async def verify_contact(client: httpx.AsyncClient, contact: str) -> httpx.Response:
    code = latest_code(contact)
    response = await client.post("/api/v1/auth/verify", json={"contact": contact, "code": code})
    assert response.status_code == 200, response.text
    assert "session_token" not in response.json()
    return response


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


async def donate(
    client: httpx.AsyncClient,
    token: str,
    amount_minor: int,
    message: str = "",
) -> dict[str, Any]:
    created = await client.post(
        "/api/v1/donations",
        json={"amount_minor": amount_minor, "message": message},
        headers=bearer(token),
    )
    assert created.status_code == 201, created.text
    confirmed = await send_webhook(client, created.json()["payment_id"], "succeeded")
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
