import math

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from support import bearer, donate, register

from santa.models import AtmosphereState, User

HUGE_AMOUNT = 5_000_000_000_000_000_000


@pytest.mark.asyncio
async def test_atmosphere_levels_personal_levels_and_formulas(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    donor = await register(client, "AtmoDonor", "atmo@example.com")
    await register(client, "AtmoFriend", "atmofriend@example.com")
    three_rub = await donate(client, donor["session_token"], 100, "Мелочь")
    assert three_rub["atmosphere"]["points_added"] == 0.0
    first = await donate(client, donor["session_token"], HUGE_AMOUNT, "Большой подарок")
    assert first["atmosphere"]["level"] == 1
    assert first["atmosphere"]["level_up"] is False
    second = await donate(client, donor["session_token"], HUGE_AMOUNT, "Ещё большой")
    assert second["atmosphere"]["level"] == 2
    assert second["atmosphere"]["level_up"] is True
    expected_points = 2 * (1 + math.log2(HUGE_AMOUNT / 100))
    stats = (await client.get("/api/v1/stats")).json()
    atmosphere = stats["atmosphere"]
    assert atmosphere["points"] == pytest.approx(expected_points)
    assert atmosphere["level"] == 2
    assert atmosphere["level_name"] == "Хлопушка"
    assert atmosphere["global_bonus"] == 0.05
    assert atmosphere["current_threshold"] == 100.0
    assert atmosphere["next_threshold"] == 500.0
    assert atmosphere["progress"] == pytest.approx((expected_points - 100) / 400)
    me = (await client.get("/api/v1/me", headers=bearer(donor["session_token"]))).json()
    assert me["level"]["number"] == 3
    assert me["level"]["name"] == "Даритель"
    assert me["level"]["badge"] == "Даритель"
    assert me["level"]["personal_mult"] == 1.10
    assert me["next_level_points"] == 200.0
    multiplier = 1.05 * 1.10
    assert me["tickets"] == pytest.approx(expected_points * multiplier)
    assert me["chance"] == pytest.approx(min(1.0, 0.5 * multiplier))
    assert me["points"] == pytest.approx(expected_points)


@pytest.mark.asyncio
async def test_atmosphere_level_never_resets(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "LevelKeeper", "keeper@example.com")
    await register(client, "LevelFriend", "keeper2@example.com")
    await donate(client, donor["session_token"], HUGE_AMOUNT, "Раз")
    await donate(client, donor["session_token"], HUGE_AMOUNT, "Два")
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["atmosphere"]["level"] == 2
    async with app.state.ctx.session_factory() as session:
        await session.execute(update(AtmosphereState).where(AtmosphereState.id == 1).values(total_points=0.0))
        await session.commit()
    await donate(client, donor["session_token"], 100, "Без очков")
    stats_after = (await client.get("/api/v1/stats")).json()
    assert stats_after["atmosphere"]["level"] == 2
    assert stats_after["atmosphere"]["level_name"] == "Хлопушка"
    assert stats_after["atmosphere"]["points"] == 0.0
    async with app.state.ctx.session_factory() as session:
        state = await session.scalar(select(AtmosphereState).where(AtmosphereState.id == 1))
        assert state is not None
        assert state.current_level == 2


@pytest.mark.asyncio
async def test_chance_is_capped_at_one(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "Lucky", "lucky@example.com")
    await register(client, "LuckyFriend", "lucky2@example.com")
    async with app.state.ctx.session_factory() as session:
        await session.execute(
            insert(AtmosphereState)
            .values(id=1, total_points=1_000_000.0, current_level=8)
            .on_conflict_do_update(
                index_elements=[AtmosphereState.id],
                set_={"total_points": 1_000_000.0, "current_level": 8},
            )
        )
        await session.execute(
            update(User).where(User.id == donor["user"]["id"]).values(personal_points=20_000.0, personal_level=7)
        )
        await session.commit()
    me = (await client.get("/api/v1/me", headers=bearer(donor["session_token"]))).json()
    assert me["level"]["number"] == 7
    assert me["level"]["name"] == "Легенда"
    assert me["level"]["personal_mult"] == 1.5
    assert me["next_level_points"] is None
    assert me["tickets"] == pytest.approx(60_000.0)
    assert me["chance"] == 1.0
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["atmosphere"]["level"] == 8
    assert stats["atmosphere"]["level_name"] == "Легенда"
    assert stats["atmosphere"]["global_bonus"] == 1.0
    assert stats["atmosphere"]["next_threshold"] is None
    assert stats["atmosphere"]["progress"] == 1.0


@pytest.mark.asyncio
async def test_stats_contract_fields(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/stats")
    assert response.status_code == 200
    body = response.json()
    assert body["collected_minor"] == 0
    assert body["goal_minor"] == 100_000_000
    assert body["min_donation_minor"] == 100
    assert body["donors_count"] == 0
    assert body["gifts_count"] == 0
    assert body["online"] == 0
    assert body["phase"] == "active"
    assert set(body["dates"]) == {"donations_start", "deadline", "reveal_at", "draw_at"}
    assert body["server_time"].endswith("Z") or "+00:00" in body["server_time"]


@pytest.mark.asyncio
async def test_bonus_calculation_from_spec(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "BonusSanta", "bonus@example.com")
    await register(client, "BonusFriend", "bonusfriend@example.com")
    async with app.state.ctx.session_factory() as session:
        await session.execute(
            insert(AtmosphereState)
            .values(id=1, total_points=10_000.0, current_level=5)
            .on_conflict_do_update(
                index_elements=[AtmosphereState.id],
                set_={"total_points": 10_000.0, "current_level": 5},
            )
        )
        await session.execute(
            update(User).where(User.id == donor["user"]["id"]).values(personal_points=1_000.0, personal_level=5)
        )
        await session.commit()
    result = await donate(client, donor["session_token"], 10_000, "Проверка бонусов")
    points_added = 1 + math.log2(100)
    assert result["atmosphere"]["points_added"] == pytest.approx(points_added)
    assert result["atmosphere"]["level"] == 5
    assert result["atmosphere"]["level_up"] is False
    expected_points = 1_000.0 + points_added
    me = (await client.get("/api/v1/me", headers=bearer(donor["session_token"]))).json()
    assert me["level"]["number"] == 5
    assert me["level"]["name"] == "Тайный Санта"
    assert me["level"]["badge"] == "Тайный Санта"
    assert me["level"]["personal_mult"] == 1.20
    assert me["next_level_points"] == 5_000.0
    assert me["points"] == pytest.approx(expected_points)
    assert me["tickets"] == pytest.approx(expected_points * 1.25 * 1.20)
    assert me["chance"] == pytest.approx(min(1.0, 0.5 * 1.25 * 1.20))
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["atmosphere"]["level"] == 5
    assert stats["atmosphere"]["level_name"] == "Фейерверк"
    assert stats["atmosphere"]["global_bonus"] == 0.25
