from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from support import admin_headers, bearer, donate, register, update_config

from santa.core.contracts import DonationsContract
from santa.models import Gift


@pytest.mark.asyncio
async def test_received_gifts_page_and_reveal(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "RevealDonor", "reveal-donor@example.com")
    recipient = await register(client, "RevealRecipient", "reveal-recipient@example.com")
    recipient_headers = bearer(str(recipient["session_token"]))
    for index in range(3):
        await donate(client, str(donor["session_token"]), 1000, f"Подарок {index}")
    before = await client.get("/api/v1/me/gifts/received", params={"limit": 1}, headers=recipient_headers)
    assert before.status_code == 200
    before_body = before.json()
    assert len(before_body["items"]) == 1
    assert before_body["next_cursor"]
    assert before_body["items"][0]["donor"] is None
    second = await client.get(
        "/api/v1/me/gifts/received",
        params={"limit": 5, "cursor": before_body["next_cursor"]},
        headers=recipient_headers,
    )
    assert second.status_code == 200
    assert len(second.json()["items"]) == 2
    assert second.json()["next_cursor"] is None
    admin = await admin_headers(client, app)
    now = datetime.now(UTC)
    await update_config(
        client,
        admin,
        donations_start=now - timedelta(hours=4),
        deadline=now - timedelta(hours=3),
        reveal_at=now - timedelta(hours=2),
        draw_at=now - timedelta(hours=1),
    )
    revealed = await client.get("/api/v1/me/gifts/received", headers=recipient_headers)
    assert revealed.status_code == 200
    assert all(item["donor"]["nickname"] == "RevealDonor" for item in revealed.json()["items"])


@pytest.mark.asyncio
async def test_reassign_from_blocked_and_empty_assign_pending(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "ReassignDonor", "reassign-donor@example.com")
    await register(client, "ReassignRecipient", "reassign-recipient@example.com")
    await register(client, "ReassignReplacement", "reassign-replacement@example.com")
    await donate(client, str(donor["session_token"]), 1000, "Подарок")
    async with app.state.ctx.session_factory() as session:
        gift = await session.scalar(select(Gift).where(Gift.donor_id == donor["user"]["id"]))
        assert gift is not None
        assert gift.recipient_id is not None
        blocked_recipient_id = gift.recipient_id
        donations = app.state.ctx.services.find(DonationsContract)
        assert donations is not None
        assert await donations.assign_pending(session) == 0
        changed = await donations.reassign_from_blocked(session, blocked_recipient_id)
        await session.commit()
        assert changed == 1
    async with app.state.ctx.session_factory() as session:
        gift = await session.scalar(select(Gift).where(Gift.donor_id == donor["user"]["id"]))
        assert gift is not None
        assert gift.recipient_id is not None
        assert gift.recipient_id != blocked_recipient_id
        assert gift.recipient_id != donor["user"]["id"]
        assert gift.status == "assigned"
        total = await session.scalar(select(func.count(Gift.id)))
        assert total == 1
