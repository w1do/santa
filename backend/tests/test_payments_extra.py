from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from support import bearer, create_donation, register

from santa.core.errors import AppError
from santa.models import AuthSession, Payment
from santa.modules.cms.client import (
    CmsPlan,
    CmsSubscribeResult,
    CmsSubscription,
    CmsUnauthorizedError,
    CmsUnavailableError,
    CmsValidationError,
)
from santa.modules.payments.service import PaymentService


@pytest.mark.asyncio
async def test_reuse_pending_payment_without_plan_code(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "ReusePlan", "reuse-plan@example.com")
    await register(client, "ReuseReceiver", "reuse-receiver@example.com")
    async with app.state.ctx.session_factory() as session:
        payment = Payment(
            id=uuid4(),
            user_id=donor["user"]["id"],
            amount_minor=1000,
            message="",
            status="pending",
            idempotency_key="reuse-key",
        )
        session.add(payment)
        await session.commit()
        payment_id = str(payment.id)
    created = await create_donation(
        client,
        str(donor["session_token"]),
        1000,
        idempotency_key="reuse-key",
    )
    assert created["payment_id"] == payment_id
    assert created["redirect_url"]
    async with app.state.ctx.session_factory() as session:
        stored = await session.get(Payment, payment.id)
        assert stored is not None
        assert stored.plan_code is not None


@pytest.mark.asyncio
async def test_amount_mismatch_from_subscription_plan_without_payment(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "PlanMismatch", "plan-mismatch@example.com")
    await register(client, "PlanMismatchReceiver", "plan-mismatch-receiver@example.com")
    cms = app.state.ctx.cms
    original = cms.create_subscription

    async def mismatched(
        token: str, plan_code: str, return_url: str | None, idempotency_key: str
    ) -> CmsSubscribeResult:
        result = await original(token, plan_code, return_url, idempotency_key)
        plan = CmsPlan(code=plan_code, name="Bad", price_minor=900, currency="RUB", interval="month")
        subscription = CmsSubscription(
            id=result.subscription.id,
            status="pending",
            grants_access=False,
            plan=plan,
            payment=None,
        )
        return CmsSubscribeResult(subscription=subscription, payment=None)

    cms.create_subscription = mismatched  # type: ignore[method-assign]
    response = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000},
        headers={**bearer(str(donor["session_token"])), "Idempotency-Key": "mismatch-plan"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "payment_amount_mismatch"


@pytest.mark.asyncio
async def test_subscription_without_payment_uses_plan_price_and_grants_access(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "NoPaymentDonor", "no-payment-donor@example.com")
    await register(client, "NoPaymentReceiver", "no-payment-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 1000)
    sub = cms.last_subscription()
    sub.payment = None
    sub.status = "active"
    sub.grants_access = True
    status = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert status.status_code == 200
    assert status.json()["status"] == "paid"


@pytest.mark.asyncio
async def test_missing_cms_subscription_keeps_payment_pending(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "MissingSub", "missing-sub@example.com")
    await register(client, "MissingSubReceiver", "missing-sub-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 1000)
    cms.subscriptions.clear()
    status = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert status.status_code == 200
    assert status.json()["status"] == "pending"


@pytest.mark.asyncio
async def test_match_by_cms_payment_id(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "MatchPayId", "match-pay-id@example.com")
    await register(client, "MatchPayIdReceiver", "match-pay-id-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 1000)
    sub = cms.last_subscription()
    assert sub.payment is not None
    async with app.state.ctx.session_factory() as session:
        payment = await session.scalar(select(Payment).where(Payment.user_id == donor["user"]["id"]))
        assert payment is not None
        payment.cms_subscription_id = None
        payment.cms_payment_id = sub.payment.id
        await session.commit()
    cms.complete_last("succeeded")
    status = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert status.status_code == 200
    assert status.json()["status"] == "paid"


@pytest.mark.asyncio
async def test_cancel_without_subscription_clears_pending_flag(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "NoSubCancel", "no-sub-cancel@example.com")
    async with app.state.ctx.session_factory() as session:
        payment = Payment(
            id=uuid4(),
            user_id=donor["user"]["id"],
            amount_minor=1000,
            message="",
            status="paid",
            idempotency_key="no-sub",
            cms_cancel_pending=True,
        )
        session.add(payment)
        await session.commit()
        payment_id = payment.id
    for task in app.state.ctx.tasks:
        await task(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        stored = await session.get(Payment, payment_id)
        assert stored is not None
        assert stored.cms_cancel_pending is False


@pytest.mark.asyncio
async def test_cancel_without_tokens_keeps_pending_flag(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "NoTokenCancel", "no-token-cancel@example.com")
    async with app.state.ctx.session_factory() as session:
        payment = Payment(
            id=uuid4(),
            user_id=donor["user"]["id"],
            amount_minor=1000,
            message="",
            status="paid",
            idempotency_key="no-token",
            cms_subscription_id="sub-missing",
            cms_cancel_pending=True,
        )
        session.add(payment)
        await session.commit()
        payment_id = payment.id
    app.state.ctx.cms.expire_tokens("no-token-cancel@example.com")
    for task in app.state.ctx.tasks:
        await task(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        stored = await session.get(Payment, payment_id)
        assert stored is not None
        assert stored.cms_cancel_pending is True


@pytest.mark.asyncio
async def test_cancel_unauthorized_session_is_deleted(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "UnauthorizedCancel", "unauthorized-cancel@example.com")
    async with app.state.ctx.session_factory() as session:
        payment = Payment(
            id=uuid4(),
            user_id=donor["user"]["id"],
            amount_minor=1000,
            message="",
            status="paid",
            idempotency_key="unauth-cancel",
            cms_subscription_id="cms-sub-x",
            cms_cancel_pending=True,
        )
        session.add(payment)
        await session.commit()
        payment_id = payment.id
    app.state.ctx.cms.expire_tokens("unauthorized-cancel@example.com")
    for task in app.state.ctx.tasks:
        await task(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        stored = await session.get(Payment, payment_id)
        assert stored is not None
        assert stored.cms_cancel_pending is True
        sessions = list(await session.scalars(select(AuthSession)))
        assert sessions == []


@pytest.mark.asyncio
async def test_plan_listing_failure_maps_to_503(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "PlanFail", "plan-fail@example.com")
    cms = app.state.ctx.cms

    async def failing_plans() -> list[CmsPlan]:
        raise CmsUnavailableError()

    cms.list_plans = failing_plans  # type: ignore[method-assign]
    response = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000},
        headers={**bearer(str(donor["session_token"])), "Idempotency-Key": "plan-fail"},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "cms_unavailable"


@pytest.mark.asyncio
async def test_create_subscription_unauthorized_and_validation_errors(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    donor = await register(client, "CreateFail", "create-fail@example.com")
    cms = app.state.ctx.cms

    async def unauthorized(
        token: str,
        plan_code: str,
        return_url: str | None,
        idempotency_key: str,
    ) -> CmsSubscribeResult:
        raise CmsUnauthorizedError()

    cms.create_subscription = unauthorized  # type: ignore[method-assign]
    response = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000},
        headers={**bearer(str(donor["session_token"])), "Idempotency-Key": "unauth-create"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"

    donor2 = await register(client, "CreateValidation", "create-validation@example.com")
    cms.create_subscription = _validation_failure  # type: ignore[method-assign]
    response2 = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000},
        headers={**bearer(str(donor2["session_token"])), "Idempotency-Key": "valid-create"},
    )
    assert response2.status_code == 422
    assert response2.json()["error"]["code"] == "validation_failed"


async def _validation_failure(
    token: str,
    plan_code: str,
    return_url: str | None,
    idempotency_key: str,
) -> CmsSubscribeResult:
    raise CmsValidationError("bad", {"plan_code": ["Unknown"]})


@pytest.mark.asyncio
async def test_service_without_tokens_or_cipher(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "NoTokenService", "no-token-service@example.com")
    ctx = app.state.ctx
    service = PaymentService(ctx)
    async with ctx.session_factory() as session:
        sessions = list(await session.scalars(select(AuthSession)))
        for row in sessions:
            await session.delete(row)
        await session.commit()
    async with ctx.session_factory() as session:
        with pytest.raises(AppError) as no_tokens:
            await service.create_payment(
                session,
                donor["user"]["id"],
                1000,
                "",
                "no-token-key",
                "http://localhost/return",
            )
        assert no_tokens.value.code == "unauthorized"
    async with ctx.session_factory() as session:
        payment = Payment(
            id=uuid4(),
            user_id=donor["user"]["id"],
            amount_minor=1000,
            message="",
            status="pending",
            idempotency_key="no-token-status",
            cms_subscription_id="sub-x",
        )
        session.add(payment)
        await session.commit()
        with pytest.raises(AppError) as status_no_tokens:
            await service.payment_status(session, donor["user"]["id"], str(payment.id))
        assert status_no_tokens.value.code == "unauthorized"
    with pytest.raises(AppError) as missing:
        async with ctx.session_factory() as session:
            await service._reconcile(session, uuid4())
    assert missing.value.code == "not_found"


@pytest.mark.asyncio
async def test_service_without_cipher_or_corrupted_token(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "BrokenCipher", "broken-cipher@example.com")
    ctx = app.state.ctx
    original_cipher = ctx.token_cipher
    async with ctx.session_factory() as session:
        payment = Payment(
            id=uuid4(),
            user_id=donor["user"]["id"],
            amount_minor=1000,
            message="",
            status="pending",
            idempotency_key="broken-cipher",
            cms_subscription_id="sub-x",
        )
        row = await session.scalar(select(AuthSession))
        assert row is not None
        row.cms_token_encrypted = "broken"
        session.add(payment)
        await session.commit()
    service = PaymentService(ctx)
    async with ctx.session_factory() as session:
        with pytest.raises(AppError) as corrupted:
            await service.payment_status(session, donor["user"]["id"], str(payment.id))
        assert corrupted.value.code == "unauthorized"
    ctx.token_cipher = None
    async with ctx.session_factory() as session:
        with pytest.raises(AppError) as no_cipher:
            await service.payment_status(session, donor["user"]["id"], str(payment.id))
        assert no_cipher.value.code == "unauthorized"
    ctx.token_cipher = original_cipher


@pytest.mark.asyncio
async def test_background_amount_mismatch_is_logged_not_raised(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "BgMismatch", "bg-mismatch@example.com")
    await register(client, "BgMismatchReceiver", "bg-mismatch-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 1000)
    cms.set_amount(900)
    cms.complete_last("succeeded")
    for task in app.state.ctx.tasks:
        await task(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        payment = await session.scalar(select(Payment).where(Payment.user_id == donor["user"]["id"]))
        assert payment is not None
        assert payment.status == "failed"
    status = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert status.status_code == 200
    assert status.json()["status"] == "failed"


@pytest.mark.asyncio
async def test_list_subscriptions_cms_errors(app: FastAPI, client: httpx.AsyncClient) -> None:
    cms = app.state.ctx.cms
    cms.auto_succeed = False
    donor = await register(client, "ListFail", "list-fail@example.com")
    await register(client, "ListFailReceiver", "list-fail-receiver@example.com")
    token = str(donor["session_token"])
    created = await create_donation(client, token, 1000)

    async def unavailable(token_value: str) -> list[CmsSubscription]:
        raise CmsUnavailableError()

    cms.list_subscriptions = unavailable  # type: ignore[method-assign]
    response = await client.get(f"/api/v1/payments/{created['payment_id']}/status", headers=bearer(token))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "cms_unavailable"

    async def unauthorized(token_value: str) -> list[CmsSubscription]:
        raise CmsUnauthorizedError()

    donor2 = await register(client, "ListUnauth", "list-unauth@example.com")
    await register(client, "ListUnauthReceiver", "list-unauth-receiver@example.com")
    token2 = str(donor2["session_token"])
    created2 = await create_donation(client, token2, 1000)
    cms.list_subscriptions = unauthorized  # type: ignore[method-assign]
    service = PaymentService(app.state.ctx)
    async with app.state.ctx.session_factory() as session:
        with pytest.raises(AppError) as failed:
            await service.payment_status(session, donor2["user"]["id"], created2["payment_id"])
        assert failed.value.code == "unauthorized"
