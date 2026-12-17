from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.contracts import PaymentIntentView, PaymentOutcome
from santa.core.errors import AppError
from santa.core.time import utcnow
from santa.models import Payment
from santa.modules.payments.provider import MockPaymentProvider, PaymentProvider


class PaymentService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx
        self._provider: PaymentProvider = MockPaymentProvider()

    async def create_payment(
        self,
        session: AsyncSession,
        user_id: int,
        amount_minor: int,
        message: str,
        outcome: str,
    ) -> PaymentIntentView:
        if outcome not in ("success", "fail"):
            raise AppError("validation_failed", "Недопустимый исход платежа", 422)
        intent = await self._provider.create_payment(amount_minor, outcome)
        payment = Payment(
            id=UUID(intent.payment_id),
            user_id=user_id,
            amount_minor=amount_minor,
            message=message,
            outcome=outcome,
            status=intent.status,
        )
        session.add(payment)
        await session.flush()
        return PaymentIntentView(payment_id=str(payment.id), status=payment.status, amount_minor=payment.amount_minor)

    async def confirm_payment(self, session: AsyncSession, user_id: int, payment_id: str) -> PaymentOutcome:
        try:
            parsed_id = UUID(payment_id)
        except ValueError:
            raise AppError("not_found", "Платёж не найден", 404) from None
        payment = await session.scalar(
            select(Payment).where(Payment.id == parsed_id, Payment.user_id == user_id).with_for_update()
        )
        if payment is None:
            raise AppError("not_found", "Платёж не найден", 404)
        if payment.status in ("paid", "failed"):
            return PaymentOutcome(
                status=payment.status,
                amount_minor=payment.amount_minor,
                message=payment.message,
            )
        decision = await self._provider.confirm_payment(str(payment.id), payment.outcome)
        payment.confirmed_at = utcnow()
        payment.status = "paid" if decision.status == "succeeded" else "failed"
        await session.flush()
        return PaymentOutcome(
            status=payment.status,
            amount_minor=payment.amount_minor,
            message=payment.message,
        )
