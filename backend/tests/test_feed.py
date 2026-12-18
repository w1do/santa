from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from support import admin_headers, donate, register, update_config


@pytest.mark.asyncio
async def test_feed_card_shows_donor_badge_and_hides_recipient(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    donor = await register(client, "FeedDonor", "feed@example.com")
    await register(client, "FeedRecipient", "feedrecipient@example.com")
    await donate(client, donor["session_token"], 10_000, "С наступающим!")
    await donate(client, donor["session_token"], 10_000, "От души!")
    feed = await client.get("/api/v1/feed")
    assert feed.status_code == 200
    body = feed.json()
    assert body["next_cursor"] is None
    item = body["items"][0]
    assert item["donor"]["nickname"] == "FeedDonor"
    assert item["donor"]["badge"] == "Снежинка"
    assert item["donor"]["level"] == 2
    assert item["donor"]["public_id"].startswith("Santa #")
    assert item["donor"]["avatar_seed"]
    assert item["recipient"] is None
    assert item["amount_minor"] == 10_000
    assert item["message"] == "От души!"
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
    after = (await client.get("/api/v1/feed")).json()
    shown = after["items"][0]
    assert shown["recipient"] is not None
    assert shown["recipient"]["nickname"].startswith("Feed")
    assert "avatar_seed" in shown["recipient"]


@pytest.mark.asyncio
async def test_feed_pagination_and_public_access(client: httpx.AsyncClient) -> None:
    donor = await register(client, "Pager", "pager@example.com")
    await register(client, "PagerFriend", "pagerfriend@example.com")
    for index in range(3):
        await donate(client, donor["session_token"], 1000 + index * 100, f"Сообщение {index}")
    first = await client.get("/api/v1/feed", params={"limit": 2})
    assert first.status_code == 200
    first_body = first.json()
    assert len(first_body["items"]) == 2
    assert first_body["next_cursor"]
    assert first_body["items"][0]["message"] == "Сообщение 2"
    second = await client.get(
        "/api/v1/feed",
        params={"limit": 2, "cursor": first_body["next_cursor"]},
    )
    assert len(second.json()["items"]) == 1
    assert second.json()["next_cursor"] is None
    invalid_limit = await client.get("/api/v1/feed", params={"limit": 101})
    assert invalid_limit.status_code == 422
    invalid_cursor = await client.get("/api/v1/feed", params={"cursor": "'; DROP TABLE gifts; --"})
    assert invalid_cursor.status_code == 422
    no_auth = await client.get("/api/v1/feed")
    assert no_auth.status_code == 200
