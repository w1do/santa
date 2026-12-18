import asyncio

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from support import create_donation, register

from santa.core.contracts import DonationsContract, PaymentsContract
from santa.core.levels import atmosphere_points
from santa.models import AtmosphereState, Donation, Gift, User

FIRST_AMOUNT = 10_000
SECOND_AMOUNT = 1_000


@pytest.mark.asyncio
async def test_parallel_donations_keep_all_points(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    first_donor = await register(client, "ParallelOne", "parallel-one@example.com")
    second_donor = await register(client, "ParallelTwo", "parallel-two@example.com")
    first_payment = await create_donation(client, str(first_donor["session_token"]), FIRST_AMOUNT, "Первый")
    second_payment = await create_donation(client, str(second_donor["session_token"]), SECOND_AMOUNT, "Второй")
    cms.complete_last("succeeded", email="parallel-one@example.com")
    cms.complete_last("succeeded", email="parallel-two@example.com")
    ctx = app.state.ctx
    payments = ctx.services.find(PaymentsContract)
    assert payments is not None
    async with ctx.session_factory() as first_session, ctx.session_factory() as second_session:
        await asyncio.gather(
            payments.payment_status(first_session, first_donor["user"]["id"], first_payment["payment_id"]),
            payments.payment_status(second_session, second_donor["user"]["id"], second_payment["payment_id"]),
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


@pytest.mark.asyncio
async def test_parallel_confirmations_of_same_payment_are_idempotent(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "ParallelSame", "parallel-same@example.com")
    await register(client, "ParallelReceiver", "parallel-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 1500)
    cms.complete_last("succeeded")
    ctx = app.state.ctx
    payments = ctx.services.find(PaymentsContract)
    donations = ctx.services.find(DonationsContract)
    assert payments is not None and donations is not None

    async def confirm() -> str:
        async with ctx.session_factory() as session:
            view = await payments.payment_status(session, donor["user"]["id"], created["payment_id"])
            return view.status

    statuses = await asyncio.gather(confirm(), confirm(), confirm())
    assert statuses == ["paid", "paid", "paid"]
    async with ctx.session_factory() as session:
        assert await session.scalar(select(func.count(Donation.id))) == 1
        assert await session.scalar(select(func.count(Gift.id))) == 1
