import math

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from support import admin_headers, bearer, donate, register, send_webhook

from santa.models import Donation, Gift, User


@pytest.mark.asyncio
async def test_donation_100_rub_creates_gift_and_atmosphere_points(
    client: httpx.AsyncClient,
) -> None:
    donor = await register(client, "MaxPower", "max@example.com")
    await register(client, "Den4ik", "den@example.com")
    token = donor["session_token"]
    created = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 10_000, "message": "С наступающим!"},
        headers=bearer(token),
    )
    assert created.status_code == 201
    assert created.json()["status"] == "pending"
    assert created.json()["amount_minor"] == 10_000
    payment_id = created.json()["payment_id"]
    history = await client.get("/api/v1/me/donations", headers=bearer(token))
    assert history.json()["items"] == []
    stats_before = (await client.get("/api/v1/stats")).json()
    assert stats_before["collected_minor"] == 0
    assert stats_before["gifts_count"] == 0
    assert stats_before["atmosphere"]["points"] == 0.0
    confirmed = await send_webhook(client, payment_id)
    assert confirmed.status_code == 200
    body = confirmed.json()
    assert body["status"] == "paid"
    expected_points = 1 + math.log2(100)
    assert body["donation"]["amount_minor"] == 10_000
    assert body["donation"]["points"] == pytest.approx(expected_points)
    assert body["donation"]["gift"]["status"] == "assigned"
    assert body["gift"]["id"] == body["donation"]["gift"]["id"]
    assert body["atmosphere"]["points_added"] == pytest.approx(expected_points)
    assert body["atmosphere"]["level"] == 1
    assert body["atmosphere"]["level_up"] is False
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["collected_minor"] == 10_000
    assert stats["gifts_count"] == 1
    assert stats["donors_count"] == 1
    assert stats["atmosphere"]["points"] == pytest.approx(expected_points)
    me = (await client.get("/api/v1/me", headers=bearer(token))).json()
    assert me["totals"] == {"donated_minor": 10_000, "gifts_sent": 1, "gifts_received": 0}
    assert me["points"] == pytest.approx(expected_points)


@pytest.mark.asyncio
async def test_donation_one_rub_gives_no_points_but_gift(client: httpx.AsyncClient) -> None:
    donor = await register(client, "OneRub", "one@example.com")
    await register(client, "Receiver", "receiver@example.com")
    result = await donate(client, donor["session_token"], 100, "Просто так")
    assert result["donation"]["points"] == 0.0
    assert result["atmosphere"]["points_added"] == 0.0
    assert result["gift"]["status"] == "assigned"
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["atmosphere"]["points"] == 0.0
    assert stats["gifts_count"] == 1
    assert stats["collected_minor"] == 100


@pytest.mark.asyncio
async def test_donation_below_minimum_and_long_message(client: httpx.AsyncClient) -> None:
    donor = await register(client, "Validator", "validator@example.com")
    await register(client, "Receiver2", "receiver2@example.com")
    headers = bearer(donor["session_token"])
    too_small = await client.post("/api/v1/donations", json={"amount_minor": 99}, headers=headers)
    assert too_small.status_code == 422
    assert too_small.json()["error"]["code"] == "validation_failed"
    zero = await client.post("/api/v1/donations", json={"amount_minor": 0}, headers=headers)
    assert zero.status_code == 422
    long_message = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000, "message": "а" * 501},
        headers=headers,
    )
    assert long_message.status_code == 422
    assert long_message.json()["error"]["code"] == "validation_failed"
    outcome = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000, "outcome": "success"},
        headers=headers,
    )
    assert outcome.status_code == 422
    assert outcome.json()["error"]["code"] == "validation_failed"
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["gifts_count"] == 0
    anonymous = await client.post("/api/v1/donations", json={"amount_minor": 1000})
    assert anonymous.status_code == 401


@pytest.mark.asyncio
async def test_failed_webhook_creates_nothing(client: httpx.AsyncClient) -> None:
    donor = await register(client, "FailPay", "fail@example.com")
    await register(client, "Receiver3", "receiver3@example.com")
    headers = bearer(donor["session_token"])
    created = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 5000, "message": "Не пройдёт"},
        headers=headers,
    )
    assert created.status_code == 201
    failed = await send_webhook(client, created.json()["payment_id"], "failed")
    assert failed.status_code == 200
    assert failed.json()["status"] == "failed"
    assert failed.json()["donation"] is None
    history = await client.get("/api/v1/me/donations", headers=headers)
    assert history.json()["items"] == []
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["collected_minor"] == 0
    assert stats["gifts_count"] == 0
    assert stats["atmosphere"]["points"] == 0.0


@pytest.mark.asyncio
async def test_webhook_is_idempotent_and_rejects_bad_signature(client: httpx.AsyncClient) -> None:
    donor = await register(client, "Idem", "idem@example.com")
    await register(client, "Receiver4", "receiver4@example.com")
    headers = bearer(donor["session_token"])
    created = await client.post("/api/v1/donations", json={"amount_minor": 1000}, headers=headers)
    payment_id = created.json()["payment_id"]
    unsigned = await send_webhook(client, payment_id, secret=None)
    assert unsigned.status_code == 401
    wrong = await send_webhook(client, payment_id, secret="wrong-secret")
    assert wrong.status_code == 401
    first = await send_webhook(client, payment_id)
    assert first.status_code == 200
    second = await send_webhook(client, payment_id)
    assert second.status_code == 200
    assert second.json()["donation"]["id"] == first.json()["donation"]["id"]
    assert second.json()["atmosphere"]["level_up"] is False
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["gifts_count"] == 1
    assert stats["collected_minor"] == 1000
    history = await client.get("/api/v1/me/donations", headers=headers)
    assert len(history.json()["items"]) == 1
    missing = await send_webhook(client, "not-a-uuid")
    assert missing.status_code == 404


@pytest.mark.asyncio
async def test_client_confirm_endpoint_is_removed(client: httpx.AsyncClient) -> None:
    donor = await register(client, "NoConfirm", "noconfirm@example.com")
    headers = bearer(donor["session_token"])
    created = await client.post("/api/v1/donations", json={"amount_minor": 1000}, headers=headers)
    payment_id = created.json()["payment_id"]
    response = await client.post(f"/api/v1/payments/{payment_id}/confirm", headers=headers)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_blocked_user_cannot_donate(app: FastAPI, client: httpx.AsyncClient) -> None:
    admin = await admin_headers(client, app)
    blocked = await register(client, "BlockedUser", "blocked@example.com")
    target_id = blocked["user"]["id"]
    block = await client.post(
        f"/api/v1/admin/users/{target_id}/block",
        json={"reason": "Нарушение правил"},
        headers=admin,
    )
    assert block.status_code == 200
    assert block.json()["is_blocked"] is True
    response = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000, "message": "Попытка"},
        headers=bearer(blocked["session_token"]),
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "user_blocked"


@pytest.mark.asyncio
async def test_donations_history_and_pagination(client: httpx.AsyncClient) -> None:
    donor = await register(client, "Historian", "hist@example.com")
    await register(client, "Receiver5", "receiver5@example.com")
    headers = bearer(donor["session_token"])
    for index in range(3):
        await donate(client, donor["session_token"], 1000 + index * 100, f"Подарок {index}")
    first_page = await client.get("/api/v1/me/donations", params={"limit": 2}, headers=headers)
    assert first_page.status_code == 200
    body = first_page.json()
    assert len(body["items"]) == 2
    assert body["next_cursor"]
    assert body["items"][0]["message"] == "Подарок 2"
    assert body["items"][0]["gift"]["status"] == "assigned"
    second_page = await client.get(
        "/api/v1/me/donations",
        params={"limit": 2, "cursor": body["next_cursor"]},
        headers=headers,
    )
    assert len(second_page.json()["items"]) == 1
    assert second_page.json()["next_cursor"] is None
    bad_cursor = await client.get("/api/v1/me/donations", params={"cursor": "1; DROP TABLE users"}, headers=headers)
    assert bad_cursor.status_code == 422


@pytest.mark.asyncio
async def test_donations_closed_outside_active_phase(app: FastAPI, client: httpx.AsyncClient) -> None:
    from datetime import UTC, datetime, timedelta

    from support import update_config

    admin = await admin_headers(client, app)
    donor = await register(client, "Early", "early@example.com")
    now = datetime.now(UTC)
    await update_config(
        client,
        admin,
        donations_start=now + timedelta(hours=1),
        deadline=now + timedelta(hours=2),
        reveal_at=now + timedelta(hours=2),
        draw_at=now + timedelta(hours=3),
    )
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["phase"] == "before_start"
    response = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000},
        headers=bearer(donor["session_token"]),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "donations_closed"
    async with app.state.ctx.session_factory() as session:
        count = await session.scalar(select(func.count(Gift.id)))
        assert count == 0


@pytest.mark.asyncio
async def test_donation_records_reference_valid_users(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "Checker", "checker@example.com")
    await register(client, "CheckerTwo", "checker2@example.com")
    await donate(client, donor["session_token"], 2000, "Проверка")
    async with app.state.ctx.session_factory() as session:
        donation = await session.scalar(select(Donation))
        gift = await session.scalar(select(Gift))
        assert donation is not None and gift is not None
        assert donation.user_id == donor["user"]["id"]
        assert gift.donor_id == donor["user"]["id"]
        recipient = await session.get(User, gift.recipient_id)
        assert recipient is not None
        assert recipient.id != donor["user"]["id"]
