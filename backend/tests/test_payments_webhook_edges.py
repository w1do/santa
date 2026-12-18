import asyncio
import hashlib
import hmac
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import build_settings, reset_schema
from fastapi import FastAPI
from sqlalchemy import func, select
from support import PAYMENT_WEBHOOK_SECRET, bearer, register, send_webhook, webhook_body, webhook_headers

from santa.main import create_app
from santa.models import Donation, Gift, Payment


@pytest.mark.asyncio
async def test_webhook_validation_and_unknown_payment(client: httpx.AsyncClient) -> None:
    donor = await register(client, "WebhookEdge", "webhook-edge@example.com")
    client.cookies.clear()
    created = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000},
        headers=bearer(str(donor["session_token"])),
    )
    assert created.status_code == 201
    invalid_body = b'{"payment_id": "not-valid", "status": "pending"}'
    invalid = await client.post(
        "/api/v1/payments/webhook",
        content=invalid_body,
        headers=webhook_headers(invalid_body),
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_failed"
    assert invalid.json()["error"]["details"]["errors"]
    unknown_body = f'{{"payment_id": "{uuid4()}", "status": "succeeded"}}'.encode()
    unknown = await client.post(
        "/api/v1/payments/webhook",
        content=unknown_body,
        headers=webhook_headers(unknown_body),
    )
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "not_found"


@pytest.mark.asyncio
async def test_webhook_accepts_sha256_prefix_and_failed_status(client: httpx.AsyncClient) -> None:
    donor = await register(client, "WebhookPrefix", "webhook-prefix@example.com")
    client.cookies.clear()
    created = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000},
        headers=bearer(str(donor["session_token"])),
    )
    assert created.status_code == 201
    body = f'{{"payment_id": "{created.json()["payment_id"]}", "status": "failed"}}'.encode()
    signature = hmac.new(PAYMENT_WEBHOOK_SECRET.encode("utf-8"), body, hashlib.sha256).hexdigest()
    failed = await client.post(
        "/api/v1/payments/webhook",
        content=body,
        headers={"Content-Type": "application/json", "X-Santa-Signature": f"sha256={signature}"},
    )
    assert failed.status_code == 200
    assert failed.json()["status"] == "failed"
    assert failed.json()["donation"] is None


@pytest.mark.asyncio
async def test_webhook_records_provider_event_id_and_ignores_repeat(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    donor = await register(client, "WebhookEvent", "webhook-event@example.com")
    await register(client, "WebhookEventReceiver", "webhook-event-receiver@example.com")
    created = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1000},
        headers=bearer(str(donor["session_token"])),
    )
    assert created.status_code == 201
    payment_id = created.json()["payment_id"]
    first = await send_webhook(client, payment_id, event_id="event-123")
    assert first.status_code == 200
    assert first.json()["status"] == "paid"
    async with app.state.ctx.session_factory() as session:
        payment = await session.get(Payment, UUID(payment_id))
        assert payment is not None
        assert payment.provider_event_id == "event-123"
    repeat = await send_webhook(client, payment_id, event_id="event-123")
    assert repeat.status_code == 200
    assert repeat.json()["donation"]["id"] == first.json()["donation"]["id"]
    async with app.state.ctx.session_factory() as session:
        payments = await session.scalar(select(func.count(Payment.id)))
        donations = await session.scalar(select(func.count(Donation.id)))
        gifts = await session.scalar(select(func.count(Gift.id)))
        assert payments == 1
        assert donations == 1
        assert gifts == 1
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["collected_minor"] == 1000
    assert stats["gifts_count"] == 1


@pytest.mark.asyncio
async def test_concurrent_webhooks_create_effect_once(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "RaceDonor", "race-donor@example.com")
    await register(client, "RaceReceiver", "race-receiver@example.com")
    created = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 2500, "message": "Гонка"},
        headers=bearer(donor["session_token"]),
    )
    assert created.status_code == 201
    body = webhook_body(created.json()["payment_id"], "succeeded", event_id="race-event")
    headers = webhook_headers(body)
    transport = httpx.ASGITransport(app=app)
    async with (
        httpx.AsyncClient(transport=transport, base_url="http://test") as first,
        httpx.AsyncClient(transport=transport, base_url="http://test") as second,
    ):
        responses = await asyncio.gather(
            first.post("/api/v1/payments/webhook", content=body, headers=headers),
            second.post("/api/v1/payments/webhook", content=body, headers=headers),
        )
    assert [response.status_code for response in responses] == [200, 200]
    donation_ids = {
        response.json()["donation"]["id"] for response in responses if response.json().get("donation") is not None
    }
    assert len(donation_ids) == 1
    async with app.state.ctx.session_factory() as session:
        assert await session.scalar(select(func.count(Donation.id))) == 1
        assert await session.scalar(select(func.count(Gift.id))) == 1
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["collected_minor"] == 2500
    assert stats["gifts_count"] == 1


@pytest.mark.asyncio
async def test_dev_mock_webhook_completes_payment_once(client: httpx.AsyncClient) -> None:
    donor = await register(client, "MockDonor", "mock-donor@example.com")
    await register(client, "MockReceiver", "mock-receiver@example.com")
    created = await client.post(
        "/api/v1/donations",
        json={"amount_minor": 1500, "message": "Мок"},
        headers=bearer(donor["session_token"]),
    )
    assert created.status_code == 201
    payment_id = created.json()["payment_id"]
    first = await client.post(f"/api/v1/payments/dev/mock-webhook/{payment_id}", params={"status": "succeeded"})
    assert first.status_code == 200
    assert first.json()["status"] == "paid"
    assert first.json()["donation"]["id"]
    repeat = await client.post(f"/api/v1/payments/dev/mock-webhook/{payment_id}", params={"status": "succeeded"})
    assert repeat.status_code == 200
    assert repeat.json()["donation"]["id"] == first.json()["donation"]["id"]
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["collected_minor"] == 1500
    assert stats["gifts_count"] == 1


@pytest.mark.asyncio
async def test_dev_mock_webhook_is_absent_in_prod() -> None:
    settings = build_settings()
    settings.env = "prod"
    settings.payment_provider = "http"
    await reset_schema(settings)
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
            response = await http_client.post(
                f"/api/v1/payments/dev/mock-webhook/{uuid4()}",
                params={"status": "succeeded"},
            )
            assert response.status_code == 404
