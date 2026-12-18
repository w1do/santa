import asyncio

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from support import bearer, register

from santa.core.contracts import DonationsContract, PaymentsContract
from santa.core.levels import atmosphere_points
from santa.models import AtmosphereState, Donation, Gift, User

FIRST_AMOUNT = 10_000
SECOND_AMOUNT = 1_000


@pytest.mark.asyncio
async def test_parallel_donations_keep_all_points(app: FastAPI, client: httpx.AsyncClient) -> None:
    first_donor = await register(client, "ParallelOne", "parallel-one@example.com")
    second_donor = await register(client, "ParallelTwo", "parallel-two@example.com")
    first_payment = await client.post(
        "/api/v1/donations",
        json={"amount_minor": FIRST_AMOUNT, "message": "Первый"},
        headers=bearer(first_donor["session_token"]),
    )
    second_payment = await client.post(
        "/api/v1/donations",
        json={"amount_minor": SECOND_AMOUNT, "message": "Второй"},
        headers=bearer(second_donor["session_token"]),
    )
    assert first_payment.status_code == 201
    assert second_payment.status_code == 201

    ctx = app.state.ctx
    payments = ctx.services.find(PaymentsContract)
    donations = ctx.services.find(DonationsContract)
    assert payments is not None
    assert donations is not None

    async def confirm(payment_id: str) -> None:
        async with ctx.session_factory() as session:
            outcome = await payments.apply_webhook(session, payment_id, "succeeded")
            await donations.fulfill(
                session,
                outcome.payment_id,
                outcome.user_id,
                outcome.amount_minor,
                outcome.message,
            )

    await asyncio.gather(
        confirm(first_payment.json()["payment_id"]),
        confirm(second_payment.json()["payment_id"]),
    )

    first_points = atmosphere_points(FIRST_AMOUNT)
    second_points = atmosphere_points(SECOND_AMOUNT)
    async with ctx.session_factory() as session:
        state = await session.scalar(select(AtmosphereState).where(AtmosphereState.id == 1))
        assert state is not None
        assert state.total_points == pytest.approx(first_points + second_points)
        users = {
            user.email: user
            for user in await session.scalars(
                select(User).where(User.email.in_(["parallel-one@example.com", "parallel-two@example.com"]))
            )
        }
        assert users["parallel-one@example.com"].personal_points == pytest.approx(first_points)
        assert users["parallel-two@example.com"].personal_points == pytest.approx(second_points)
        donations_count = await session.scalar(select(func.count(Donation.id)))
        gifts_count = await session.scalar(select(func.count(Gift.id)))
        assert donations_count == 2
        assert gifts_count == 2

    stats = (await client.get("/api/v1/stats")).json()
    assert stats["atmosphere"]["points"] == pytest.approx(first_points + second_points)
