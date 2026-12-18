from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import event
from support import admin_headers, bearer, donate, register

from santa.core.contracts import DonationsContract
from santa.models import Donation, Gift, Payment, User


@contextmanager
def count_sql_queries(app: FastAPI) -> Iterator[list[str]]:
    statements: list[str] = []

    def listener(
        connection: Any,
        cursor: Any,
        statement: str,
        parameters: Any,
        context: Any,
        executemany: bool,
    ) -> None:
        statements.append(statement)

    event.listen(app.state.engine.sync_engine, "before_cursor_execute", listener)
    try:
        yield statements
    finally:
        event.remove(app.state.engine.sync_engine, "before_cursor_execute", listener)


async def seed_leaderboard(client: httpx.AsyncClient, donors: int) -> None:
    users = []
    for index in range(1, donors + 1):
        users.append(await register(client, f"Board{index}", f"board{index}@example.com"))
    await register(client, "BoardReceiver", "board-receiver@example.com")
    for user in users:
        for _ in range(3):
            await donate(client, str(user["session_token"]), 1000)


async def seed_prize_participants(client: httpx.AsyncClient, count: int) -> None:
    for index in range(1, count + 1):
        user = await register(client, f"PrizeSanta{index}", f"qprize{index}@example.com")
        for _ in range(3):
            await donate(client, str(user["session_token"]), index * 1000)


@pytest.mark.asyncio
async def test_donations_page_query_count_is_constant(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "PageDonor", "page-donor@example.com")
    await register(client, "PageReceiver", "page-receiver@example.com")
    headers = bearer(str(donor["session_token"]))
    for index in range(2):
        await donate(client, str(donor["session_token"]), 1000, f"Подарок {index}")
    with count_sql_queries(app) as first:
        first_page = await client.get("/api/v1/me/donations", params={"limit": 1}, headers=headers)
    assert first_page.status_code == 200
    for index in range(2, 6):
        await donate(client, str(donor["session_token"]), 1000, f"Подарок {index}")
    with count_sql_queries(app) as second:
        second_page = await client.get("/api/v1/me/donations", params={"limit": 1}, headers=headers)
    assert second_page.status_code == 200
    assert len(second_page.json()["items"]) == 1
    assert len(second) == len(first)
    assert len(second) <= 4


@pytest.mark.asyncio
async def test_assign_pending_query_count_is_constant(app: FastAPI) -> None:
    async with app.state.ctx.session_factory() as session:
        users = []
        for index in range(6):
            user = User(
                public_id=f"Santa #pending{index}",
                nickname=f"Pending{index}",
                email=f"pending{index}@example.com",
                cms_user_id=f"pending-{index}",
                avatar_seed="seed",
                is_admin=False,
                is_blocked=False,
                personal_points=0.0,
                personal_level=1,
            )
            session.add(user)
            users.append(user)
        await session.flush()
        for index in range(5):
            payment = Payment(
                user_id=users[index].id,
                amount_minor=1000,
                message="",
                status="paid",
            )
            session.add(payment)
            await session.flush()
            donation = Donation(
                user_id=users[index].id,
                payment_id=payment.id,
                amount_minor=1000,
                message="",
                points=0.0,
            )
            session.add(donation)
            await session.flush()
            session.add(
                Gift(
                    donation_id=donation.id,
                    donor_id=users[index].id,
                    recipient_id=None,
                    amount_minor=1000,
                    message="",
                    status="unassigned",
                )
            )
        await session.commit()
        donations = app.state.ctx.services.find(DonationsContract)
        assert donations is not None
        with count_sql_queries(app) as statements:
            assigned = await donations.assign_pending(session)
            await session.commit()
    assert assigned == 5
    assert len(statements) <= 4
    assert sum("FROM users" in statement for statement in statements) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("participants", [4, 10])
async def test_draw_query_count_does_not_grow_with_winners(
    app: FastAPI,
    client: httpx.AsyncClient,
    participants: int,
) -> None:
    await seed_prize_participants(client, participants)
    admin = await admin_headers(client, app)
    with count_sql_queries(app) as statements:
        draw = await client.post("/api/v1/admin/draw", headers=admin)
    assert draw.status_code == 200, draw.text
    assert len(draw.json()["payouts"]) == participants
    assert len(statements) <= 42
    assert sum("users.public_id IN" in statement for statement in statements) == 1


@pytest.mark.asyncio
async def test_leaderboard_snapshot_query_count_is_constant(app: FastAPI, client: httpx.AsyncClient) -> None:
    await seed_leaderboard(client, 4)
    admin = await admin_headers(client, app)
    with count_sql_queries(app) as statements:
        freeze = await client.post("/api/v1/admin/results/freeze", headers=admin)
    assert freeze.status_code == 200, freeze.text
    assert len(statements) <= 18
    assert sum("GROUP BY gifts.donor_id" in statement for statement in statements) == 1
    assert sum("users.id IN" in statement for statement in statements) == 1
