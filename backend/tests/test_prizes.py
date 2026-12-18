import httpx
import pytest
from fastapi import FastAPI
from support import admin_headers, donate, register

from santa.modules.prizes.service import PRIZE_SHARE_BP, SHARE_SCALE


async def add_participants(
    client: httpx.AsyncClient,
    count: int,
) -> list[dict[str, object]]:
    participants: list[dict[str, object]] = []
    for index in range(1, count + 1):
        user = await register(client, f"PrizeSanta{index}", f"prize{index}@example.com")
        for _ in range(3):
            await donate(client, str(user["session_token"]), index * 1000, f"Приз {index}")
        participants.append(user)
    return participants


@pytest.mark.asyncio
async def test_draw_with_ten_participants_and_repeat_conflict(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    participants = await add_participants(client, 10)
    admin = await admin_headers(client, app)
    board_before = (await client.get("/api/v1/leaderboard", params={"board": "santa_index"})).json()
    assert len(board_before["items"]) == 10
    freeze = await client.post("/api/v1/admin/results/freeze", headers=admin)
    assert freeze.status_code == 200
    draw = await client.post("/api/v1/admin/draw", headers=admin)
    assert draw.status_code == 200
    body = draw.json()
    assert len(body["payouts"]) == 10
    total_pool = sum(3 * index * 1000 for index in range(1, 11))
    fund = int(total_pool * 0.30)
    payouts_page = (await client.get("/api/v1/admin/payouts", headers=admin)).json()
    assert payouts_page["draw"]["id"] == body["draw_id"]
    assert payouts_page["draw"]["total_pool_minor"] == total_pool
    assert payouts_page["draw"]["fund_minor"] == fund
    payouts = payouts_page["items"]
    assert len(payouts) == 10
    expected_order = [item["user"]["public_id"] for item in board_before["items"]]
    assert [payout["user"]["public_id"] for payout in payouts] == expected_order
    for payout in payouts:
        rank = payout["rank"]
        assert payout["share"] == pytest.approx(PRIZE_SHARE_BP[rank] / SHARE_SCALE)
        assert payout["amount_minor"] > 0
        assert payout["status"] == "mock"
    assert [payout["rank"] for payout in payouts] == list(range(1, 11))
    assert sum(payout["amount_minor"] for payout in payouts) == fund
    assert payouts[0]["amount_minor"] == int(fund * 0.40)
    assert payouts[1]["amount_minor"] == int(fund * 0.20)
    assert payouts[2]["amount_minor"] == int(fund * 0.10)
    repeated = await client.post("/api/v1/admin/draw", headers=admin)
    assert repeated.status_code == 409
    assert repeated.json()["error"]["code"] == "already_drawn"
    payouts_after = (await client.get("/api/v1/admin/payouts", headers=admin)).json()
    assert len(payouts_after["items"]) == 10
    leaderboard = (await client.get("/api/v1/leaderboard", params={"board": "santa_index"})).json()
    assert leaderboard["frozen"] is True
    audit = (await client.get("/api/v1/admin/audit", params={"limit": 50}, headers=admin)).json()
    assert "draw_completed" in [item["action"] for item in audit["items"]]
    assert len(participants) == 10


@pytest.mark.asyncio
async def test_draw_with_seven_participants_splits_rest_seven_ways(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    await add_participants(client, 7)
    admin = await admin_headers(client, app)
    draw = await client.post("/api/v1/admin/draw", headers=admin)
    assert draw.status_code == 200
    payouts = draw.json()["payouts"]
    assert len(payouts) == 7
    assert payouts[3]["share"] == pytest.approx(PRIZE_SHARE_BP[4] / SHARE_SCALE)
    assert payouts[6]["share"] == pytest.approx(PRIZE_SHARE_BP[7] / SHARE_SCALE)
    assert payouts[0]["share"] == pytest.approx(0.40)
    assert payouts[1]["share"] == pytest.approx(0.20)
    assert payouts[2]["share"] == pytest.approx(0.10)
    leaderboard = (await client.get("/api/v1/leaderboard", params={"board": "amount"})).json()
    assert leaderboard["frozen"] is True


@pytest.mark.asyncio
async def test_draw_freezes_results_if_not_frozen(app: FastAPI, client: httpx.AsyncClient) -> None:
    await add_participants(client, 4)
    admin = await admin_headers(client, app)
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["phase"] == "active"
    draw = await client.post("/api/v1/admin/draw", headers=admin)
    assert draw.status_code == 200
    assert len(draw.json()["payouts"]) == 4
    leaderboard = (await client.get("/api/v1/leaderboard", params={"board": "amount"})).json()
    assert leaderboard["frozen"] is True
    stats_after = (await client.get("/api/v1/stats")).json()
    assert stats_after["phase"] == "drawn"
    repeat = await client.post("/api/v1/admin/draw", headers=admin)
    assert repeat.status_code == 409
