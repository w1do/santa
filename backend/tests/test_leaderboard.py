from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from support import admin_headers, bearer, donate, register, update_config


async def seed_board(client: httpx.AsyncClient) -> dict[str, dict[str, object]]:
    users: dict[str, dict[str, object]] = {}
    for nickname, email in (
        ("Alice", "alice@example.com"),
        ("Bob", "bob@example.com"),
        ("Carol", "carol@example.com"),
        ("Dave", "dave@example.com"),
    ):
        users[nickname] = await register(client, nickname, email)
    await donate(client, str(users["Alice"]["session_token"]), 1000)
    await donate(client, str(users["Alice"]["session_token"]), 1000)
    for _ in range(3):
        await donate(client, str(users["Bob"]["session_token"]), 1000)
    for _ in range(4):
        await donate(client, str(users["Carol"]["session_token"]), 2000)
    for _ in range(3):
        await donate(client, str(users["Dave"]["session_token"]), 5000)
    return users


@pytest.mark.asyncio
async def test_leaderboard_threshold_and_boards(client: httpx.AsyncClient) -> None:
    await seed_board(client)
    amount = (await client.get("/api/v1/leaderboard", params={"board": "amount"})).json()
    assert amount["board"] == "amount"
    assert amount["frozen"] is False
    assert amount["frozen_at"] is None
    names = [item["user"]["nickname"] for item in amount["items"]]
    assert names == ["Dave", "Carol", "Bob"]
    assert "Alice" not in names
    first = amount["items"][0]
    assert first["rank"] == 1
    assert first["total_minor"] == 15000
    assert first["gifts_count"] == 3
    assert first["unique_recipients"] >= 1
    assert first["santa_index"] == pytest.approx(first["total_minor"] / 100 * first["unique_recipients"])
    assert first["user"]["badge"]
    assert first["user"]["level"] >= 1
    count = (await client.get("/api/v1/leaderboard", params={"board": "count"})).json()
    assert [item["user"]["nickname"] for item in count["items"]] == ["Carol", "Dave", "Bob"]
    assert count["items"][0]["gifts_count"] == 4
    index = (await client.get("/api/v1/leaderboard", params={"board": "santa_index"})).json()
    indexes = [item["santa_index"] for item in index["items"]]
    assert indexes == sorted(indexes, reverse=True)
    assert all(item["gifts_count"] >= 3 for item in index["items"])
    limited = (await client.get("/api/v1/leaderboard", params={"board": "amount", "limit": 2})).json()
    assert len(limited["items"]) == 2
    assert [item["rank"] for item in limited["items"]] == [1, 2]
    invalid_board = await client.get("/api/v1/leaderboard", params={"board": "hacked"})
    assert invalid_board.status_code == 422
    invalid_limit = await client.get("/api/v1/leaderboard", params={"limit": 0})
    assert invalid_limit.status_code == 422


@pytest.mark.asyncio
async def test_forced_freeze_and_immutability(app: FastAPI, client: httpx.AsyncClient) -> None:
    users = await seed_board(client)
    headers = await admin_headers(client, app)
    before = (await client.get("/api/v1/leaderboard", params={"board": "amount"})).json()
    freeze = await client.post("/api/v1/admin/results/freeze", headers=headers)
    assert freeze.status_code == 200
    frozen_at = freeze.json()["frozen_at"]
    frozen = (await client.get("/api/v1/leaderboard", params={"board": "amount"})).json()
    assert frozen["frozen"] is True
    assert frozen["frozen_at"] == frozen_at
    assert frozen["items"] == before["items"]
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["phase"] == "frozen"
    attempt = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1_000_000, "message": "После фиксации"},
        headers=bearer(str(users["Alice"]["session_token"])),
    )
    assert attempt.status_code == 409
    assert attempt.json()["error"]["code"] == "donations_closed"
    after = (await client.get("/api/v1/leaderboard", params={"board": "amount"})).json()
    assert after["items"] == frozen["items"]
    again = await client.post("/api/v1/admin/results/freeze", headers=headers)
    assert again.status_code == 200
    assert again.json()["frozen_at"] == frozen_at


@pytest.mark.asyncio
async def test_deadline_freezes_results_automatically(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    await seed_board(client)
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
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["phase"] == "frozen"
    frozen = (await client.get("/api/v1/leaderboard", params={"board": "count"})).json()
    assert frozen["frozen"] is True
    assert frozen["frozen_at"] is not None
    assert len(frozen["items"]) == 3
    opened = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000},
        headers=bearer(str((await register(client, "Late", "late@example.com"))["session_token"])),
    )
    assert opened.status_code == 409
