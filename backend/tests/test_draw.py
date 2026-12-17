from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from support import admin_headers, bearer, donate, login, register, update_config

from santa.models import Gift, User


@pytest.mark.asyncio
async def test_single_participant_gift_is_unassigned_then_assigned_on_join(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    donor = await register(client, "SoloSanta", "solo@example.com")
    result = await donate(client, donor["session_token"], 5000, "Жду друга")
    gift_id = result["gift"]["id"]
    assert result["gift"]["status"] == "unassigned"
    history = await client.get("/api/v1/me/donations", headers=bearer(donor["session_token"]))
    assert history.json()["items"][0]["gift"]["status"] == "unassigned"
    async with app.state.ctx.session_factory() as session:
        gift = await session.get(Gift, gift_id)
        assert gift is not None
        assert gift.recipient_id is None
    second = await register(client, "SecondSanta", "second@example.com")
    async with app.state.ctx.session_factory() as session:
        gift = await session.get(Gift, gift_id)
        assert gift is not None
        assert gift.recipient_id == second["user"]["id"]
        assert gift.status == "assigned"
    received = await client.get("/api/v1/me/gifts/received", headers=bearer(second["session_token"]))
    items = received.json()["items"]
    assert len(items) == 1
    assert items[0]["message"] == "Жду друга"
    assert items[0]["donor"] is None


@pytest.mark.asyncio
async def test_recipient_is_never_the_donor(app: FastAPI, client: httpx.AsyncClient) -> None:
    users = []
    for index in range(3):
        users.append(await register(client, f"Santa{index}", f"santa{index}@example.com"))
    for user in users:
        await donate(client, user["session_token"], 1500, "Подарок")
        await donate(client, user["session_token"], 1600, "Ещё подарок")
    async with app.state.ctx.session_factory() as session:
        gifts = list(await session.scalars(select(Gift)))
        assert len(gifts) == 6
        for gift in gifts:
            assert gift.recipient_id is not None
            assert gift.recipient_id != gift.donor_id
            assert gift.status == "assigned"


@pytest.mark.asyncio
async def test_gift_secrecy_and_reveal(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "SecretDonor", "secret@example.com")
    result = await donate(client, donor["session_token"], 3000, "Тайный подарок")
    gift_id = result["gift"]["id"]
    recipient = await register(client, "SecretRecipient", "recipient@example.com")
    stranger = await register(client, "Curious", "curious@example.com")
    donor_view = await client.get(f"/api/v1/gifts/{gift_id}", headers=bearer(donor["session_token"]))
    assert donor_view.status_code == 200
    assert donor_view.json()["donor"]["nickname"] == "SecretDonor"
    assert donor_view.json()["recipient"] is None
    assert donor_view.json()["revealed"] is False
    recipient_view = await client.get(f"/api/v1/gifts/{gift_id}", headers=bearer(recipient["session_token"]))
    assert recipient_view.status_code == 200
    assert recipient_view.json()["donor"] is None
    assert recipient_view.json()["recipient"]["nickname"] == "SecretRecipient"
    stranger_view = await client.get(f"/api/v1/gifts/{gift_id}", headers=bearer(stranger["session_token"]))
    assert stranger_view.status_code == 403
    assert stranger_view.json()["error"]["code"] == "forbidden"
    anonymous = await client.get(f"/api/v1/gifts/{gift_id}")
    assert anonymous.status_code == 401
    missing = await client.get("/api/v1/gifts/999999", headers=bearer(donor["session_token"]))
    assert missing.status_code == 404
    received_before = await client.get(
        "/api/v1/me/gifts/received",
        headers=bearer(recipient["session_token"]),
    )
    assert received_before.json()["items"][0]["donor"] is None
    feed_before = await client.get("/api/v1/feed")
    feed_item = next(item for item in feed_before.json()["items"] if item["id"] == gift_id)
    assert feed_item["recipient"] is None
    headers = await admin_headers(client, app)
    now = datetime.now(UTC)
    await update_config(
        client,
        headers,
        donations_start=now - timedelta(hours=3),
        deadline=now - timedelta(hours=1),
        reveal_at=now - timedelta(hours=1),
        draw_at=now + timedelta(hours=1),
    )
    donor_after = await client.get(f"/api/v1/gifts/{gift_id}", headers=bearer(donor["session_token"]))
    assert donor_after.json()["recipient"]["nickname"] == "SecretRecipient"
    assert donor_after.json()["revealed"] is True
    recipient_after = await client.get(f"/api/v1/gifts/{gift_id}", headers=bearer(recipient["session_token"]))
    assert recipient_after.json()["donor"]["nickname"] == "SecretDonor"
    received_after = await client.get(
        "/api/v1/me/gifts/received",
        headers=bearer(recipient["session_token"]),
    )
    assert received_after.json()["items"][0]["donor"]["nickname"] == "SecretDonor"
    feed_after = await client.get("/api/v1/feed")
    shown = next(item for item in feed_after.json()["items"] if item["id"] == gift_id)
    assert shown["recipient"]["nickname"] == "SecretRecipient"


@pytest.mark.asyncio
async def test_blocked_recipient_leaves_pool_and_gift_is_reassigned(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    donor = await register(client, "DonorOne", "donor1@example.com")
    result = await donate(client, donor["session_token"], 4000, "Подарок")
    gift_id = result["gift"]["id"]
    recipient = await register(client, "RecipientOne", "recipient1@example.com")
    admin = await admin_headers(client, app)
    boss = await login(client, email="admin@santa.local")
    block = await client.post(
        f"/api/v1/admin/users/{recipient['user']['id']}/block",
        json={"reason": "Спам"},
        headers=admin,
    )
    assert block.status_code == 200
    async with app.state.ctx.session_factory() as session:
        gift = await session.get(Gift, gift_id)
        assert gift is not None
        assert gift.recipient_id != recipient["user"]["id"]
        assert gift.recipient_id == boss["user"]["id"]
        assert gift.status == "assigned"
    second = await donate(client, donor["session_token"], 4100, "Второй подарок")
    async with app.state.ctx.session_factory() as session:
        fresh = await session.get(Gift, second["gift"]["id"])
        assert fresh is not None
        assert fresh.recipient_id != recipient["user"]["id"]
        assert fresh.recipient_id != donor["user"]["id"]
    unblock = await client.post(
        f"/api/v1/admin/users/{recipient['user']['id']}/unblock",
        headers=admin,
    )
    assert unblock.status_code == 200
    assert unblock.json()["is_blocked"] is False
    async with app.state.ctx.session_factory() as session:
        blocked_user = await session.get(User, recipient["user"]["id"])
        assert blocked_user is not None
        assert blocked_user.is_blocked is False
