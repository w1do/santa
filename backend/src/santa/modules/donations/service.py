import random
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.audit import record_audit
from santa.core.config import get_config, resolve_phase
from santa.core.contracts import Actor, AtmosphereContract, PaymentsContract
from santa.core.errors import AppError
from santa.core.events import AtmosphereLevelReached, DonationConfirmed
from santa.core.levels import atmosphere_points
from santa.core.pagination import parse_cursor
from santa.core.schemas import (
    AtmosphereConfirmView,
    DonationConfirmView,
    DonationCreatedView,
    DonationItem,
    DonationPage,
    GiftConfirmView,
    GiftRef,
    ReceivedGiftItem,
    ReceivedPage,
    StatsView,
    UserMini,
)
from santa.core.time import ensure_utc, utcnow
from santa.models import Donation, Gift, Payment, User
from santa.modules.donations.schemas import MAX_MESSAGE_LENGTH

LEADERBOARD_CACHE_KEY = "leaderboard_cache"


class DonationService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def create(
        self,
        session: AsyncSession,
        user: User,
        amount_minor: int,
        message: str,
        idempotency_key: str | None = None,
        return_url: str | None = None,
    ) -> DonationCreatedView:
        if user.is_blocked:
            raise AppError("user_blocked", "Пользователь заблокирован", 403)
        config = await get_config(session)
        if amount_minor < config.min_donation_minor:
            raise AppError(
                "validation_failed",
                "Сумма меньше минимального доната",
                422,
                {"min_donation_minor": config.min_donation_minor},
            )
        if len(message) > MAX_MESSAGE_LENGTH:
            raise AppError(
                "validation_failed",
                "Сообщение длиннее 500 символов",
                422,
                {"max_length": MAX_MESSAGE_LENGTH},
            )
        phase, _ = await resolve_phase(session, config, utcnow())
        if phase != "active":
            raise AppError("donations_closed", "Приём донатов закрыт", 409, {"phase": phase})
        payments = self._ctx.services.find(PaymentsContract)
        if payments is None:
            raise AppError("conflict", "Модуль платежей выключен", 409)
        resolved_return_url = return_url or self._ctx.settings.payment_return_url
        if not resolved_return_url:
            raise AppError("payment_return_url_unavailable", "URL возврата после оплаты не настроен", 503)
        intent = await payments.create_payment(
            session,
            user.id,
            amount_minor,
            message,
            idempotency_key or "",
            resolved_return_url,
        )
        return DonationCreatedView(
            payment_id=intent.payment_id,
            status=intent.status,
            amount_minor=intent.amount_minor,
            redirect_url=intent.redirect_url,
        )

    async def fulfill(
        self,
        session: AsyncSession,
        payment_id: str,
        user_id: int,
        amount_minor: int,
        message: str,
    ) -> DonationConfirmView:
        try:
            payment_uuid = UUID(payment_id)
        except ValueError:
            raise AppError("not_found", "Платёж не найден", 404) from None
        payment = await session.scalar(select(Payment).where(Payment.id == payment_uuid).with_for_update())
        if payment is None:
            raise AppError("not_found", "Платёж не найден", 404)
        existing = await session.scalar(select(Donation).where(Donation.payment_id == payment_uuid))
        if existing is not None:
            existing_gift = await session.scalar(select(Gift).where(Gift.donation_id == existing.id))
            if existing_gift is None:
                raise AppError("internal", "Подарок доната не найден", 500)
            level = await self._global_level(session)
            return self._confirm_view(existing, existing_gift, existing.points, level, False)
        atmosphere_service = self._ctx.services.find(AtmosphereContract)
        points_added = atmosphere_points(amount_minor)
        global_level = 1
        global_level_up = False
        global_level_name = ""
        global_bonus = 0.0
        user = await session.get(User, user_id)
        if user is None:
            raise AppError("not_found", "Пользователь платежа не найден", 404)
        if atmosphere_service is not None:
            award = await atmosphere_service.award(session, user, amount_minor)
            points_added = award.points_added
            global_level = award.global_level
            global_level_up = award.global_level_up
            global_level_name = award.global_level_name
            global_bonus = award.global_bonus
        now = utcnow()
        donation = Donation(
            user_id=user.id,
            payment_id=payment_uuid,
            amount_minor=amount_minor,
            message=message,
            points=points_added,
            created_at=now,
        )
        session.add(donation)
        await session.flush()
        recipient_id = await self._pick_recipient(session, user.id)
        gift = Gift(
            donation_id=donation.id,
            donor_id=user.id,
            recipient_id=recipient_id,
            amount_minor=amount_minor,
            message=message,
            status="assigned" if recipient_id is not None else "unassigned",
            created_at=now,
        )
        session.add(gift)
        await session.flush()
        session.info.pop(LEADERBOARD_CACHE_KEY, None)
        await record_audit(
            self._ctx,
            session,
            Actor("user", user.id),
            "donation_confirmed",
            "donation",
            str(donation.id),
            {
                "amount_minor": donation.amount_minor,
                "payment_id": payment_id,
                "gift_id": gift.id,
                "recipient_assigned": recipient_id is not None,
            },
        )
        await session.commit()
        await self._ctx.bus.publish(
            DonationConfirmed(
                donation_id=donation.id,
                gift_id=gift.id,
                donor_id=user.id,
                recipient_id=recipient_id,
            )
        )
        if global_level_up:
            await self._ctx.bus.publish(
                AtmosphereLevelReached(
                    level=global_level,
                    name=global_level_name,
                    global_bonus=global_bonus,
                )
            )
        return self._confirm_view(donation, gift, points_added, global_level, global_level_up)

    async def donations_page(
        self,
        session: AsyncSession,
        user: User,
        cursor: str | None,
        limit: int,
    ) -> DonationPage:
        cursor_id = parse_cursor(cursor)
        statement = (
            select(Donation, Gift)
            .outerjoin(Gift, Gift.donation_id == Donation.id)
            .where(Donation.user_id == user.id)
            .order_by(Donation.id.desc())
            .limit(limit + 1)
        )
        if cursor_id is not None:
            statement = statement.where(Donation.id < cursor_id)
        rows = (await session.execute(statement)).all()
        page_rows = rows[:limit]
        next_cursor = str(page_rows[-1][0].id) if len(rows) > limit and page_rows else None
        items = [
            DonationItem(
                id=donation.id,
                amount_minor=donation.amount_minor,
                message=donation.message,
                points=donation.points,
                created_at=ensure_utc(donation.created_at),
                gift=GiftRef(id=gift.id, status=gift.status) if gift is not None else None,
            )
            for donation, gift in page_rows
        ]
        return DonationPage(items=items, next_cursor=next_cursor)

    async def received_page(
        self,
        session: AsyncSession,
        user: User,
        cursor: str | None,
        limit: int,
    ) -> ReceivedPage:
        cursor_id = parse_cursor(cursor)
        statement = (
            select(Gift, User)
            .join(User, Gift.donor_id == User.id)
            .where(Gift.recipient_id == user.id)
            .order_by(Gift.id.desc())
            .limit(limit + 1)
        )
        if cursor_id is not None:
            statement = statement.where(Gift.id < cursor_id)
        rows = (await session.execute(statement)).all()
        page_rows = rows[:limit]
        next_cursor = str(page_rows[-1][0].id) if len(rows) > limit and page_rows else None
        config = await get_config(session)
        revealed = utcnow() >= ensure_utc(config.reveal_at)
        items = [
            ReceivedGiftItem(
                id=gift.id,
                amount_minor=gift.amount_minor,
                message=gift.message,
                created_at=ensure_utc(gift.created_at),
                donor=UserMini(nickname=donor.nickname, public_id=donor.public_id) if revealed else None,
            )
            for gift, donor in page_rows
        ]
        return ReceivedPage(items=items, next_cursor=next_cursor)

    async def assign_pending(self, session: AsyncSession) -> int:
        statement = (
            select(Gift)
            .where(Gift.recipient_id.is_(None))
            .order_by(Gift.id)
            .limit(100)
            .with_for_update(skip_locked=True)
        )
        gifts = list(await session.scalars(statement))
        if not gifts:
            return 0
        pool = await self._recipient_pool(session)
        assigned = 0
        for gift in gifts:
            candidates = [user_id for user_id in pool if user_id != gift.donor_id]
            if not candidates:
                continue
            recipient_id = random.choice(candidates)
            gift.recipient_id = recipient_id
            gift.status = "assigned"
            assigned += 1
        if assigned:
            session.info.pop(LEADERBOARD_CACHE_KEY, None)
        return assigned

    async def reassign_from_blocked(self, session: AsyncSession, user_id: int) -> int:
        statement = (
            select(Gift)
            .where(Gift.recipient_id == user_id)
            .order_by(Gift.id)
            .limit(100)
            .with_for_update(skip_locked=True)
        )
        gifts = list(await session.scalars(statement))
        if not gifts:
            return 0
        pool = await self._recipient_pool(session, exclude={user_id})
        changed = 0
        for gift in gifts:
            candidates = [candidate_id for candidate_id in pool if candidate_id != gift.donor_id]
            replacement_id = random.choice(candidates) if candidates else None
            gift.recipient_id = replacement_id
            gift.status = "assigned" if replacement_id is not None else "unassigned"
            changed += 1
        if changed:
            session.info.pop(LEADERBOARD_CACHE_KEY, None)
        return changed

    async def _recipient_pool(self, session: AsyncSession, exclude: set[int] | None = None) -> list[int]:
        statement = select(User.id).where(User.is_blocked.is_(False)).order_by(User.id)
        user_ids = list(await session.scalars(statement))
        if exclude is None:
            return user_ids
        return [user_id for user_id in user_ids if user_id not in exclude]

    async def _pick_recipient(self, session: AsyncSession, donor_id: int) -> int | None:
        statement = (
            select(User.id)
            .where(User.is_blocked.is_(False), User.id != donor_id)
            .order_by(func.random())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        recipient_id = await session.scalar(statement)
        return recipient_id

    async def _global_level(self, session: AsyncSession) -> int:
        atmosphere = self._ctx.services.find(AtmosphereContract)
        if atmosphere is None:
            return 1
        stats: StatsView = await atmosphere.stats(session)
        return stats.atmosphere.level

    def _confirm_view(
        self,
        donation: Donation,
        gift: Gift,
        points_added: float,
        level: int,
        level_up: bool,
    ) -> DonationConfirmView:
        return DonationConfirmView(
            donation=DonationItem(
                id=donation.id,
                amount_minor=donation.amount_minor,
                message=donation.message,
                points=donation.points,
                created_at=ensure_utc(donation.created_at),
                gift=GiftRef(id=gift.id, status=gift.status),
            ),
            gift=GiftConfirmView(
                id=gift.id,
                status=gift.status,
                amount_minor=gift.amount_minor,
                message=gift.message,
                created_at=ensure_utc(gift.created_at),
            ),
            atmosphere=AtmosphereConfirmView(points_added=points_added, level=level, level_up=level_up),
        )
