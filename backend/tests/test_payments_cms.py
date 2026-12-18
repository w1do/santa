import asyncio
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from support import bearer, create_donation, donate, register, user_by_email

from santa.models import Donation, Gift, Payment


@pytest.mark.asyncio
async def test_donation_pending_creates_no_effect_until_confirmed(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "PendingDonor", "pending-donor@example.com")
    await register(client, "PendingReceiver", "pending-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 10_000, "Позже")
    assert created["status"] == "pending"
    assert created["redirect_url"].startswith("https://pay.cms.example/")
    assert cms.return_urls and f"payment={created['payment_id']}" in cms.return_urls[-1]
    status = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert status.status_code == 200
    assert status.json()["status"] == "pending"
    assert status.json()["donation"] is None
    assert (await client.get("/api/v1/stats")).json()["gifts_count"] == 0
    history = await client.get("/api/v1/me/donations", headers=bearer(token))
    assert history.json()["items"] == []
    cms.complete_last("succeeded")
    confirmed = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert confirmed.status_code == 200
    body = confirmed.json()
    assert body["status"] == "paid"
    assert body["donation"]["amount_minor"] == 10_000
    assert body["gift"]["status"] == "assigned"
    assert body["atmosphere"]["points_added"] > 0
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["collected_minor"] == 10_000
    assert stats["gifts_count"] == 1


@pytest.mark.asyncio
async def test_repeated_confirmation_gives_one_effect(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "OnceDonor", "once-donor@example.com")
    await register(client, "OnceReceiver", "once-receiver@example.com")
    token = str(donor["session_token"])
    first = await donate(client, token, 2500, "Один раз")
    second = await donate(client, token, 2500, "Один раз")
    assert first["donation"]["id"] != second["donation"]["id"]
    async with app.state.ctx.session_factory() as session:
        payment = await session.scalar(select(Payment).where(Payment.user_id == donor["user"]["id"]))
        assert payment is not None
    status = await client.get(f"/api/v1/payments/{payment.id}/status", headers=bearer(token))
    assert status.status_code == 200
    again = await client.get(f"/api/v1/payments/{payment.id}/status", headers=bearer(token))
    assert again.status_code == 200
    assert again.json()["donation"]["id"] == status.json()["donation"]["id"]
    async with app.state.ctx.session_factory() as session:
        payments = await session.scalar(select(func.count(Payment.id)))
        donations = await session.scalar(select(func.count(Donation.id)))
        gifts = await session.scalar(select(func.count(Gift.id)))
        assert payments == 2
        assert donations == 2
        assert gifts == 2


@pytest.mark.asyncio
async def test_parallel_confirmations_create_one_effect(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "RaceDonor", "race-donor@example.com")
    await register(client, "RaceReceiver", "race-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 2500, "Гонка")
    cms.complete_last("succeeded")
    transport = httpx.ASGITransport(app=app)
    headers = bearer(token)
    async with (
        httpx.AsyncClient(transport=transport, base_url="http://test") as first,
        httpx.AsyncClient(transport=transport, base_url="http://test") as second,
    ):
        responses = await asyncio.gather(
            first.get(f"/api/v1/payments/{created['payment_id']}/status", headers=headers),
            second.get(f"/api/v1/payments/{created['payment_id']}/status", headers=headers),
        )
    assert [response.status_code for response in responses] == [200, 200]
    donation_ids = {response.json()["donation"]["id"] for response in responses}
    assert len(donation_ids) == 1
    async with app.state.ctx.session_factory() as session:
        assert await session.scalar(select(func.count(Donation.id))) == 1
        assert await session.scalar(select(func.count(Gift.id))) == 1
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["collected_minor"] == 2500
    assert stats["gifts_count"] == 1


@pytest.mark.asyncio
async def test_idempotency_key_returns_same_payment_and_skips_cms(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "IdemDonor", "idem-donor@example.com")
    await register(client, "IdemReceiver", "idem-receiver@example.com")
    token = str(donor["session_token"])
    first = await create_donation(client, token, 1000, "Повтор", idempotency_key="client-key-1")
    second = await create_donation(client, token, 1000, "Повтор", idempotency_key="client-key-1")
    assert second["payment_id"] == first["payment_id"]
    assert second["redirect_url"] == first["redirect_url"]
    assert app.state.ctx.cms.create_calls == 1
    async with app.state.ctx.session_factory() as session:
        assert await session.scalar(select(func.count(Payment.id))) == 1
        payment = await session.scalar(select(Payment))
        assert payment is not None and payment.confirmed_at is None
    long_key = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000},
        headers={**bearer(token), "Idempotency-Key": "x" * 129},
    )
    assert long_key.status_code == 422


@pytest.mark.asyncio
async def test_expired_pending_payment_creates_no_effects(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "ExpiredDonor", "expired-donor@example.com")
    await register(client, "ExpiredReceiver", "expired-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 1000)
    async with app.state.ctx.session_factory() as session:
        payment = await session.scalar(select(Payment).where(Payment.id == UUID(created["payment_id"])))
        assert payment is not None
        payment.created_at = payment.created_at.replace(year=payment.created_at.year - 2)
        await session.commit()
    status = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert status.status_code == 200
    assert status.json()["status"] == "expired"
    assert status.json()["donation"] is None
    assert (await client.get("/api/v1/stats")).json()["gifts_count"] == 0


@pytest.mark.asyncio
async def test_failed_payment_creates_no_effects(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "FailDonor", "fail-donor@example.com")
    await register(client, "FailReceiver", "fail-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 5000, "Не пройдёт")
    cms.complete_last("failed")
    status = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert status.status_code == 200
    assert status.json()["status"] == "failed"
    assert status.json()["donation"] is None
    assert (await client.get("/api/v1/stats")).json()["gifts_count"] == 0
    history = await client.get("/api/v1/me/donations", headers=bearer(token))
    assert history.json()["items"] == []


@pytest.mark.asyncio
async def test_amount_mismatch_errors_and_blocks_effect(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "MismatchDonor", "mismatch-donor@example.com")
    await register(client, "MismatchReceiver", "mismatch-receiver@example.com")
    token = str(donor["session_token"])
    no_plan = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 123},
        headers={**bearer(token), "Idempotency-Key": "no-plan"},
    )
    assert no_plan.status_code == 422
    assert no_plan.json()["error"]["code"] == "payment_plan_not_found"
    created = await create_donation(client, token, 1000)
    cms.set_amount(900)
    cms.complete_last("succeeded")
    status = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert status.status_code == 422
    assert status.json()["error"]["code"] == "payment_amount_mismatch"
    assert (await client.get("/api/v1/stats")).json()["gifts_count"] == 0


@pytest.mark.asyncio
async def test_recurring_subscription_is_canceled_after_payment(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "CancelDonor", "cancel-donor@example.com")
    await register(client, "CancelReceiver", "cancel-receiver@example.com")
    token = str(donor["session_token"])
    confirmed = await donate(client, token, 1000)
    assert confirmed["status"] == "paid"
    cms = app.state.ctx.cms
    assert len(cms.cancel_calls) == 1
    assert cms.cancel_calls[0][0].startswith("cms-sub-")
    assert cms.cancel_calls[0][1].startswith("cancel-")
    assert cms.last_subscription().status == "canceled"
    async with app.state.ctx.session_factory() as session:
        payment = await session.scalar(select(Payment).where(Payment.user_id == donor["user"]["id"]))
        assert payment is not None
        assert payment.cms_cancel_pending is False
        assert payment.cms_canceled_at is not None


@pytest.mark.asyncio
async def test_cancel_failure_is_retried_without_undoing_effect(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.fail_cancel_attempts = 1
    donor = await register(client, "RetryCancel", "retry-cancel@example.com")
    await register(client, "RetryReceiver", "retry-receiver@example.com")
    token = str(donor["session_token"])
    confirmed = await donate(client, token, 1000)
    assert confirmed["status"] == "paid"
    async with app.state.ctx.session_factory() as session:
        payment = await session.scalar(select(Payment).where(Payment.user_id == donor["user"]["id"]))
        assert payment is not None
        assert payment.cms_cancel_pending is True
        assert payment.status == "paid"
    for task in app.state.ctx.tasks:
        await task(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        payment = await session.scalar(select(Payment).where(Payment.user_id == donor["user"]["id"]))
        assert payment is not None
        assert payment.cms_cancel_pending is False
        assert payment.status == "paid"
    assert len(cms.cancel_calls) == 2
    assert (await client.get("/api/v1/stats")).json()["gifts_count"] == 1


@pytest.mark.asyncio
async def test_non_recurring_plan_is_not_canceled(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.set_interval(None)
    donor = await register(client, "OneTimeDonor", "one-time-donor@example.com")
    await register(client, "OneTimeReceiver", "one-time-receiver@example.com")
    token = str(donor["session_token"])
    confirmed = await donate(client, token, 1000)
    assert confirmed["status"] == "paid"
    assert cms.cancel_calls == []


@pytest.mark.asyncio
async def test_background_reconcile_confirms_pending(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "BackgroundDonor", "background-donor@example.com")
    await register(client, "BackgroundReceiver", "background-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 2000, "Фон")
    cms.complete_last("succeeded")
    for task in app.state.ctx.tasks:
        await task(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        payment = await session.scalar(select(Payment).where(Payment.user_id == donor["user"]["id"]))
        assert payment is not None
        assert payment.status == "paid"
    status = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert status.json()["status"] == "paid"
    assert (await client.get("/api/v1/stats")).json()["gifts_count"] == 1


@pytest.mark.asyncio
async def test_cms_failure_allows_retry_with_same_idempotency_key(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.fail_create_times = 1
    donor = await register(client, "RetryDonor", "retry-donor@example.com")
    await register(client, "RetryReceiver2", "retry-receiver2@example.com")
    token = str(donor["session_token"])
    headers = {**bearer(token), "Idempotency-Key": "retry-key"}
    failed = await client.post("/api/v1/donations", json={"amount_minor": 1000}, headers=headers)
    assert failed.status_code == 503
    assert failed.json()["error"]["code"] == "cms_unavailable"
    retried = await client.post("/api/v1/donations", json={"amount_minor": 1000}, headers=headers)
    assert retried.status_code == 201
    assert retried.json()["redirect_url"]
    async with app.state.ctx.session_factory() as session:
        assert await session.scalar(select(func.count(Payment.id))) == 1
    assert cms.create_calls == 1


@pytest.mark.asyncio
async def test_status_endpoint_is_owner_only_and_missing_payment_404(
    client: httpx.AsyncClient,
) -> None:
    first = await register(client, "OwnerDonor", "owner-donor@example.com")
    await register(client, "OwnerReceiver", "owner-receiver@example.com")
    other = await register(client, "OtherDonor", "other-donor@example.com")
    created = await create_donation(client, str(first["session_token"]), 1000)
    foreign = await client.get(
        f"/api/v1/payments/{created['payment_id']}/status",
        headers=bearer(str(other["session_token"])),
    )
    assert foreign.status_code == 404
    missing = await client.get("/api/v1/payments/not-a-uuid/status", headers=bearer(str(first["session_token"])))
    assert missing.status_code == 404
    unknown = await client.get(
        "/api/v1/payments/00000000-0000-0000-0000-000000000000/status",
        headers=bearer(str(first["session_token"])),
    )
    assert unknown.status_code == 404


@pytest.mark.asyncio
async def test_webhook_and_dev_mock_are_removed(client: httpx.AsyncClient) -> None:
    webhook = await client.post("/api/v1/payments/webhook", json={"payment_id": "x", "status": "succeeded"})
    assert webhook.status_code == 404
    mock = await client.post("/api/v1/payments/dev/mock-webhook/00000000-0000-0000-0000-000000000000")
    assert mock.status_code == 404


@pytest.mark.asyncio
async def test_user_by_email_helper_returns_local_mirror(app: FastAPI, client: httpx.AsyncClient) -> None:
    await register(client, "MirrorUser", "mirror@example.com")
    user = await user_by_email(app, "mirror@example.com")
    assert user.email == "mirror@example.com"
    assert user.cms_user_id is not None
