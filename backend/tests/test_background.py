from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from support import admin_headers, donate, register, update_config


@pytest.mark.asyncio
async def test_background_tasks_freeze_and_draw_idempotently(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    for index in range(1, 4):
        user = await register(client, f"TaskSanta{index}", f"task{index}@example.com")
        for _ in range(3):
            await donate(client, user["session_token"], index * 2000, "Фон")
    admin = await admin_headers(client, app)
    now = datetime.now(UTC)
    await update_config(
        client,
        admin,
        donations_start=now - timedelta(hours=3),
        deadline=now - timedelta(hours=2),
        reveal_at=now - timedelta(hours=2),
        draw_at=now - timedelta(hours=1),
    )
    for task in app.state.ctx.tasks:
        await task(app.state.ctx)
    leaderboard = (await client.get("/api/v1/leaderboard", params={"board": "amount"})).json()
    assert leaderboard["frozen"] is True
    payouts = (await client.get("/api/v1/admin/payouts", headers=admin)).json()
    assert payouts["draw"] is not None
    assert len(payouts["items"]) == 3
    draw_id = payouts["draw"]["id"]
    for task in app.state.ctx.tasks:
        await task(app.state.ctx)
    payouts_again = (await client.get("/api/v1/admin/payouts", headers=admin)).json()
    assert payouts_again["draw"]["id"] == draw_id
    assert len(payouts_again["items"]) == 3
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["phase"] == "drawn"
