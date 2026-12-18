import hashlib
import hmac
import secrets
from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from santa.api.deps import SessionDep
from santa.core.app import AppContext
from santa.core.contracts import DonationsContract, PaymentsContract
from santa.core.errors import AppError
from santa.modules.payments.provider import MockPaymentProvider
from santa.modules.payments.schemas import PaymentWebhookRequest, PaymentWebhookResponse


def webhook_signature(ctx: AppContext, body: bytes) -> str:
    secret = ctx.settings.payment_webhook_secret
    if secret is None or not secret.get_secret_value():
        raise AppError("forbidden", "Вебхук платежей не настроен", 403)
    return hmac.new(secret.get_secret_value().encode("utf-8"), body, hashlib.sha256).hexdigest()


def check_webhook_signature(ctx: AppContext, body: bytes, provided: str) -> None:
    expected = webhook_signature(ctx, body)
    signature = provided.strip()
    if signature.startswith("sha256="):
        signature = signature[len("sha256=") :]
    if not signature or not secrets.compare_digest(signature, expected):
        raise AppError("unauthorized", "Неверная подпись вебхука", 401)


def verify_webhook_signature(ctx: AppContext, request: Request, body: bytes) -> None:
    check_webhook_signature(ctx, body, request.headers.get("X-Santa-Signature", ""))


async def process_webhook(ctx: AppContext, session: AsyncSession, body: bytes) -> PaymentWebhookResponse:
    try:
        payload = PaymentWebhookRequest.model_validate_json(body)
    except ValidationError as error:
        errors = [
            {"loc": list(item.get("loc", ())), "msg": item.get("msg", ""), "type": item.get("type", "")}
            for item in error.errors()
        ]
        raise AppError("validation_failed", "Некорректные данные запроса", 422, {"errors": errors}) from error
    payments = ctx.services.find(PaymentsContract)
    if payments is None:
        raise AppError("conflict", "Модуль платежей выключен", 409)
    outcome = await payments.apply_webhook(session, payload.payment_id, payload.status, payload.event_id)
    donation = None
    gift = None
    atmosphere = None
    if outcome.status == "paid":
        donations = ctx.services.find(DonationsContract)
        if donations is None:
            raise AppError("conflict", "Модуль донатов выключен", 409)
        view = await donations.fulfill(
            session,
            outcome.payment_id,
            outcome.user_id,
            outcome.amount_minor,
            outcome.message,
        )
        donation = view.donation
        gift = view.gift
        atmosphere = view.atmosphere
    await session.commit()
    return PaymentWebhookResponse(
        payment_id=outcome.payment_id,
        status=outcome.status,
        donation=donation,
        gift=gift,
        atmosphere=atmosphere,
    )


def build_router(ctx: AppContext) -> APIRouter:
    router = APIRouter(tags=["payments"])

    @router.post("/payments/webhook", response_model=PaymentWebhookResponse)
    async def payment_webhook(request: Request, session: SessionDep) -> PaymentWebhookResponse:
        body = await request.body()
        verify_webhook_signature(ctx, request, body)
        return await process_webhook(ctx, session, body)

    if ctx.settings.env == "dev":

        @router.post("/payments/dev/mock-webhook/{payment_id}", response_model=PaymentWebhookResponse)
        async def dev_mock_webhook(
            payment_id: str,
            session: SessionDep,
            status: Literal["succeeded", "failed"] = Query(default="succeeded", description="Исход мока"),
        ) -> PaymentWebhookResponse:
            body = MockPaymentProvider().build_event(payment_id, status)
            check_webhook_signature(ctx, body, webhook_signature(ctx, body))
            return await process_webhook(ctx, session, body)

    return router
