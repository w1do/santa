import uuid
from datetime import timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.audit import record_audit
from santa.core.contracts import Actor, DonationsContract, PaymentIntentView
from santa.core.errors import AppError
from santa.core.schemas import (
    AtmosphereConfirmView,
    DonationConfirmView,
    DonationItem,
    GiftConfirmView,
    GiftRef,
    PaymentStatusView,
)
from santa.core.time import ensure_utc, utcnow
from santa.models import AuthSession, Donation, Gift, Payment
from santa.modules.cms.client import (
    CmsError,
    CmsPlan,
    CmsSubscribeResult,
    CmsSubscription,
    CmsUnauthorizedError,
)
from santa.modules.cms.mapping import to_app_error

logger = structlog.get_logger("santa.payments")

RECURRING_INTERVALS = {"day", "month", "year"}


class PaymentService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def create_payment(
        self,
        session: AsyncSession,
        user_id: int,
        amount_minor: int,
        message: str,
        idempotency_key: str,
        return_url: str | None,
    ) -> PaymentIntentView:
        key = (idempotency_key or "").strip()
        if not key:
            key = str(uuid.uuid4())
        if len(key) > 128:
            raise AppError("validation_failed", "Idempotency-Key длиннее 128 символов", 422)
        existing = await self._find_by_key(session, user_id, key)
        if existing is not None:
            if existing.cms_payment_id or existing.status != "pending":
                return self._intent(existing, reused=True)
            payment = existing
            plan_code = payment.plan_code
            if plan_code is None:
                plan = await self._resolve_plan(amount_minor)
                plan_code = plan.code
                payment.plan_code = plan_code
        else:
            plan = await self._resolve_plan(amount_minor)
            plan_code = plan.code
            payment = Payment(
                id=uuid.uuid4(),
                user_id=user_id,
                amount_minor=amount_minor,
                message=message,
                status="pending",
                idempotency_key=key,
                plan_code=plan_code,
            )
            session.add(payment)
            await record_audit(
                self._ctx,
                session,
                Actor("user", user_id),
                "donation_requested",
                "payment",
                str(payment.id),
                {"amount_minor": amount_minor},
            )
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                existing = await self._find_by_key(session, user_id, key)
                if existing is None:
                    raise AppError("conflict", "Платёж уже создан", 409) from None
                return self._intent(existing, reused=True)
        result = await self._create_subscription(
            session,
            user_id,
            plan_code,
            _with_payment_param(return_url, str(payment.id)),
            f"donation-{payment.id}",
        )
        actual_amount: int | None = None
        if result.payment is not None:
            actual_amount = result.payment.amount_minor
        elif result.subscription.plan.price_minor:
            actual_amount = result.subscription.plan.price_minor
        if actual_amount is not None and actual_amount != amount_minor:
            payment.status = "failed"
            payment.confirmed_at = utcnow()
            await record_audit(
                self._ctx,
                session,
                Actor("system"),
                "payment_failed",
                "payment",
                str(payment.id),
                {"reason": "amount_mismatch", "expected": amount_minor, "actual": actual_amount},
            )
            await session.commit()
            raise AppError(
                "payment_amount_mismatch",
                "Сумма платежа CMS не совпадает с суммой доната",
                422,
                {"expected_minor": amount_minor, "actual_minor": actual_amount},
            )
        payment.plan_code = result.subscription.plan.code or plan_code
        payment.cms_subscription_id = result.subscription.id or None
        if result.payment is not None:
            payment.cms_payment_id = result.payment.id or None
            payment.redirect_url = result.payment.redirect_url
        await session.commit()
        return self._intent(payment)

    async def payment_status(self, session: AsyncSession, user_id: int, payment_id: str) -> PaymentStatusView:
        parsed = self._parse_payment_id(payment_id)
        payment = await session.scalar(select(Payment).where(Payment.id == parsed, Payment.user_id == user_id))
        if payment is None:
            raise AppError("not_found", "Платёж не найден", 404)
        return await self._reconcile(session, payment.id)

    async def reconcile_pending(self, session: AsyncSession) -> int:
        ids = list(
            await session.scalars(
                select(Payment.id)
                .where((Payment.status == "pending") | (Payment.cms_cancel_pending.is_(True)))
                .order_by(Payment.created_at)
                .limit(100)
            )
        )
        processed = 0
        for payment_id in ids:
            try:
                await self._reconcile(session, payment_id)
                processed += 1
            except AppError as error:
                logger.warning("Не удалось сверить платёж", payment_id=str(payment_id), code=error.code)
                await session.rollback()
            except CmsError as error:
                logger.warning("Ошибка CMS при сверке платежа", payment_id=str(payment_id), code=error.code)
                await session.rollback()
        return processed

    async def _reconcile(self, session: AsyncSession, payment_id: UUID) -> PaymentStatusView:
        payment = await session.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
        if payment is None:
            raise AppError("not_found", "Платёж не найден", 404)
        if payment.status == "paid":
            if payment.cms_cancel_pending:
                await self._try_cancel(session, payment)
            return await self._status_view(session, payment, None)
        if payment.status in ("failed", "expired"):
            return await self._status_view(session, payment, None)
        now = utcnow()
        if ensure_utc(payment.created_at) + _ttl(self._ctx) <= now:
            payment.status = "expired"
            payment.confirmed_at = now
            await record_audit(
                self._ctx,
                session,
                Actor("system"),
                "payment_expired",
                "payment",
                str(payment.id),
                {"amount_minor": payment.amount_minor},
            )
            await session.commit()
            return await self._status_view(session, payment, None)
        subscriptions = await self._list_subscriptions(session, payment.user_id)
        subscription = self._match_subscription(payment, subscriptions)
        if subscription is None:
            await session.commit()
            return await self._status_view(session, payment, None)
        cms_amount: int | None = None
        if subscription.payment is not None:
            cms_amount = subscription.payment.amount_minor
        elif subscription.plan.price_minor:
            cms_amount = subscription.plan.price_minor
        if cms_amount is not None and cms_amount != payment.amount_minor:
            payment.status = "failed"
            payment.confirmed_at = now
            await record_audit(
                self._ctx,
                session,
                Actor("system"),
                "payment_failed",
                "payment",
                str(payment.id),
                {"reason": "amount_mismatch", "expected": payment.amount_minor, "actual": cms_amount},
            )
            await session.commit()
            raise AppError(
                "payment_amount_mismatch",
                "Сумма платежа CMS не совпадает с суммой доната",
                422,
                {"expected_minor": payment.amount_minor, "actual_minor": cms_amount},
            )
        cms_status = subscription.payment.status if subscription.payment is not None else ""
        succeeded = cms_status == "succeeded" or (subscription.status == "active" and subscription.grants_access)
        failed = cms_status in ("failed", "canceled", "refunded") or subscription.status in ("canceled", "expired")
        if succeeded:
            payment.status = "paid"
            payment.confirmed_at = now
            payment.cms_subscription_id = payment.cms_subscription_id or subscription.id or None
            if subscription.payment is not None and subscription.payment.id:
                payment.cms_payment_id = payment.cms_payment_id or subscription.payment.id
            await record_audit(
                self._ctx,
                session,
                Actor("system"),
                "payment_succeeded",
                "payment",
                str(payment.id),
                {"amount_minor": payment.amount_minor},
            )
            await session.flush()
            donations = self._ctx.services.find(DonationsContract)
            if donations is None:
                raise AppError("conflict", "Модуль донатов выключен", 409)
            confirm = await donations.fulfill(
                session,
                str(payment.id),
                payment.user_id,
                payment.amount_minor,
                payment.message,
            )
            if subscription.plan.interval in RECURRING_INTERVALS and payment.cms_subscription_id:
                payment.cms_cancel_pending = True
                await session.commit()
                await self._try_cancel(session, payment)
            return await self._status_view(session, payment, confirm)
        if failed:
            payment.status = "failed"
            payment.confirmed_at = now
            await record_audit(
                self._ctx,
                session,
                Actor("system"),
                "payment_failed",
                "payment",
                str(payment.id),
                {"amount_minor": payment.amount_minor},
            )
            await session.commit()
            return await self._status_view(session, payment, None)
        await session.commit()
        return await self._status_view(session, payment, None)

    async def _try_cancel(self, session: AsyncSession, payment: Payment) -> None:
        if not payment.cms_subscription_id:
            payment.cms_cancel_pending = False
            await session.commit()
            return
        tokens = await self._user_tokens(session, payment.user_id)
        if not tokens:
            return
        for row, token in tokens:
            try:
                await self._ctx.cms.cancel_subscription(token, payment.cms_subscription_id, f"cancel-{payment.id}")
                payment.cms_cancel_pending = False
                payment.cms_canceled_at = utcnow()
                await session.commit()
                return
            except CmsUnauthorizedError:
                await session.delete(row)
                await session.commit()
            except CmsError as error:
                logger.warning(
                    "Не удалось отменить подписку CMS, повторим фоном",
                    payment_id=str(payment.id),
                    code=error.code,
                )
                return

    async def _resolve_plan(self, amount_minor: int) -> CmsPlan:
        try:
            plans = await self._ctx.cms.list_plans()
        except CmsError as error:
            raise to_app_error(error) from error
        candidates = [
            plan
            for plan in plans
            if not plan.archived and plan.price_minor == amount_minor and plan.currency.upper() in ("", "RUB")
        ]
        if not candidates:
            raise AppError(
                "payment_plan_not_found",
                "Нет тарифа CMS с суммой доната",
                422,
                {
                    "amount_minor": amount_minor,
                    "available_minor": sorted(plan.price_minor for plan in plans if not plan.archived),
                },
            )
        return sorted(candidates, key=lambda plan: plan.code)[0]

    async def _create_subscription(
        self,
        session: AsyncSession,
        user_id: int,
        plan_code: str,
        return_url: str | None,
        idempotency_key: str,
    ) -> CmsSubscribeResult:
        tokens = await self._user_tokens(session, user_id)
        if not tokens:
            raise AppError("unauthorized", "Требуется вход", 401)
        for row, token in tokens:
            try:
                return await self._ctx.cms.create_subscription(token, plan_code, return_url, idempotency_key)
            except CmsUnauthorizedError:
                await session.delete(row)
                await session.commit()
            except CmsError as error:
                raise to_app_error(error) from error
        raise AppError("unauthorized", "Сессия CMS истекла, войдите заново", 401)

    async def _list_subscriptions(self, session: AsyncSession, user_id: int) -> list[CmsSubscription]:
        tokens = await self._user_tokens(session, user_id)
        if not tokens:
            raise AppError("unauthorized", "Сессия CMS истекла, войдите заново", 401)
        for row, token in tokens:
            try:
                return await self._ctx.cms.list_subscriptions(token)
            except CmsUnauthorizedError:
                await session.delete(row)
                await session.commit()
            except CmsError as error:
                raise to_app_error(error) from error
        raise AppError("unauthorized", "Сессия CMS истекла, войдите заново", 401)

    async def _user_tokens(self, session: AsyncSession, user_id: int) -> list[tuple[AuthSession, str]]:
        cipher = self._ctx.token_cipher
        if cipher is None:
            return []
        rows = list(
            await session.scalars(
                select(AuthSession)
                .where(
                    AuthSession.user_id == user_id,
                    AuthSession.expires_at > utcnow(),
                    AuthSession.cms_token_encrypted.is_not(None),
                )
                .order_by(AuthSession.created_at.desc())
            )
        )
        tokens: list[tuple[AuthSession, str]] = []
        for row in rows:
            if not row.cms_token_encrypted:
                continue
            try:
                tokens.append((row, cipher.decrypt(row.cms_token_encrypted)))
            except ValueError:
                continue
        return tokens

    async def _find_by_key(self, session: AsyncSession, user_id: int, key: str) -> Payment | None:
        return await session.scalar(
            select(Payment).where(Payment.user_id == user_id, Payment.idempotency_key == key).limit(1)
        )

    def _intent(self, payment: Payment, *, reused: bool = False) -> PaymentIntentView:
        return PaymentIntentView(
            payment_id=str(payment.id),
            status=payment.status,
            amount_minor=payment.amount_minor,
            redirect_url=payment.redirect_url,
            reused=reused,
        )

    def _parse_payment_id(self, payment_id: str) -> UUID:
        try:
            return UUID(payment_id)
        except ValueError:
            raise AppError("not_found", "Платёж не найден", 404) from None

    def _match_subscription(
        self,
        payment: Payment,
        subscriptions: list[CmsSubscription],
    ) -> CmsSubscription | None:
        for subscription in subscriptions:
            if payment.cms_subscription_id and subscription.id == payment.cms_subscription_id:
                return subscription
            if (
                payment.cms_payment_id
                and subscription.payment is not None
                and subscription.payment.id == payment.cms_payment_id
            ):
                return subscription
        return None

    async def _status_view(
        self,
        session: AsyncSession,
        payment: Payment,
        confirm: DonationConfirmView | None,
    ) -> PaymentStatusView:
        donation_view: DonationItem | None = None
        gift_view: GiftConfirmView | None = None
        atmosphere_view: AtmosphereConfirmView | None = None
        if confirm is not None:
            donation_view = confirm.donation
            gift_view = confirm.gift
            atmosphere_view = confirm.atmosphere
        elif payment.status == "paid":
            donation = await session.scalar(select(Donation).where(Donation.payment_id == payment.id))
            if donation is not None:
                gift = await session.scalar(select(Gift).where(Gift.donation_id == donation.id))
                donation_view = DonationItem(
                    id=donation.id,
                    amount_minor=donation.amount_minor,
                    message=donation.message,
                    points=donation.points,
                    created_at=ensure_utc(donation.created_at),
                    gift=GiftRef(id=gift.id, status=gift.status) if gift is not None else None,
                )
                if gift is not None:
                    gift_view = GiftConfirmView(
                        id=gift.id,
                        status=gift.status,
                        amount_minor=gift.amount_minor,
                        message=gift.message,
                        created_at=ensure_utc(gift.created_at),
                    )
                atmosphere_view = AtmosphereConfirmView(
                    points_added=donation.points,
                    level=1,
                    level_up=False,
                )
        return PaymentStatusView(
            payment_id=str(payment.id),
            status=payment.status,
            amount_minor=payment.amount_minor,
            redirect_url=payment.redirect_url,
            confirmed_at=ensure_utc(payment.confirmed_at) if payment.confirmed_at is not None else None,
            donation=donation_view,
            gift=gift_view,
            atmosphere=atmosphere_view,
        )


def _ttl(ctx: AppContext) -> timedelta:
    return timedelta(seconds=ctx.settings.payment_ttl_seconds)


def _with_payment_param(return_url: str | None, payment_id: str) -> str | None:
    if not return_url:
        return return_url
    parts = urlsplit(return_url)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key != "payment"]
    query.append(("payment", payment_id))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
