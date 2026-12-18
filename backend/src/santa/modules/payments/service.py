from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.audit import record_audit
from santa.core.contracts import Actor, PaymentIntentView, PaymentWebhookOutcome
from santa.core.errors import AppError
from santa.core.time import utcnow
from santa.models import Payment
from santa.modules.payments.provider import MockPaymentProvider, PaymentProvider


class PaymentService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx
        use_mock = ctx.settings.env == "dev" and ctx.settings.payment_provider == "mock"
        self._provider: PaymentProvider | None = MockPaymentProvider() if use_mock else None

    async def create_payment(
        self,
        session: AsyncSession,
        user_id: int,
        amount_minor: int,
        message: str,
    ) -> PaymentIntentView:
        if self._provider is None:
            raise AppError("payment_provider_unavailable", "Платёжный провайдер не настроен", 503)
        intent = await self._provider.create_payment(amount_minor)
        payment = Payment(
            id=UUID(intent.payment_id),
            user_id=user_id,
            amount_minor=amount_minor,
            message=message,
            status=intent.status,
        )
        session.add(payment)
        await session.flush()
        return PaymentIntentView(payment_id=str(payment.id), status=payment.status, amount_minor=payment.amount_minor)

    async def apply_webhook(
        self,
        session: AsyncSession,
        payment_id: str,
        status: str,
        event_id: str | None = None,
    ) -> PaymentWebhookOutcome:
        try:
            parsed_id = UUID(payment_id)
        except ValueError:
            raise AppError("not_found", "Платёж не найден", 404) from None
        payment = await session.scalar(select(Payment).where(Payment.id == parsed_id).with_for_update())
        if payment is None:
            raise AppError("not_found", "Платёж не найден", 404)
        if event_id is not None:
            processed = await session.scalar(select(Payment).where(Payment.provider_event_id == event_id))
            if processed is not None and processed.id != payment.id:
                return PaymentWebhookOutcome(
                    status=processed.status,
                    payment_id=str(processed.id),
                    user_id=processed.user_id,
                    amount_minor=processed.amount_minor,
                    message=processed.message,
                )
        if payment.status in ("paid", "failed"):
            return PaymentWebhookOutcome(
                status=payment.status,
                payment_id=str(payment.id),
                user_id=payment.user_id,
                amount_minor=payment.amount_minor,
                message=payment.message,
            )
        payment.confirmed_at = utcnow()
        if status == "succeeded":
            payment.status = "paid"
            action = "payment_succeeded"
        elif status == "failed":
            payment.status = "failed"
            action = "payment_failed"
        else:
            raise AppError("validation_failed", "Недопустимый исход платежа", 422)
        if event_id is not None:
            payment.provider_event_id = event_id
        await record_audit(
            self._ctx,
            session,
            Actor("system"),
            action,
            "payment",
            str(payment.id),
            {"amount_minor": payment.amount_minor},
        )
        await session.flush()
        return PaymentWebhookOutcome(
            status=payment.status,
            payment_id=str(payment.id),
            user_id=payment.user_id,
            amount_minor=payment.amount_minor,
            message=payment.message,
        )
