from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from santa.core.app import AppContext
from santa.core.audit import record_audit
from santa.core.config import get_config
from santa.core.contracts import Actor, LeaderboardContract, PrizesContract
from santa.core.errors import AppError
from santa.core.events import UserBlocked, UserUnblocked
from santa.core.pagination import parse_cursor
from santa.core.schemas import PayoutPage
from santa.core.time import ensure_utc, utcnow
from santa.models import AppConfig, Donation, Gift, User
from santa.modules.admin.schemas import (
    AdminConfigUpdateRequest,
    AdminConfigView,
    AdminDonationItem,
    AdminDonationPage,
    AdminGiftRef,
    AdminUserPage,
    AdminUserRef,
    AdminUserView,
    DrawResponse,
    FreezeResponse,
)


def escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class AdminService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def list_users(
        self,
        session: AsyncSession,
        search: str | None,
        cursor: str | None,
        limit: int,
    ) -> AdminUserPage:
        cursor_id = parse_cursor(cursor)
        statement = select(User).order_by(User.id.desc()).limit(limit + 1)
        if cursor_id is not None:
            statement = statement.where(User.id < cursor_id)
        if search is not None and search.strip():
            pattern = f"%{escape_like(search.strip())}%"
            statement = statement.where(
                or_(
                    User.nickname.ilike(pattern, escape="\\"),
                    User.email.ilike(pattern, escape="\\"),
                    User.phone.ilike(pattern, escape="\\"),
                    User.public_id.ilike(pattern, escape="\\"),
                )
            )
        rows = list(await session.scalars(statement))
        page_rows = rows[:limit]
        next_cursor = str(page_rows[-1].id) if len(rows) > limit and page_rows else None
        return AdminUserPage(items=[self._user_view(user) for user in page_rows], next_cursor=next_cursor)

    async def block_user(
        self,
        session: AsyncSession,
        actor: Actor,
        user_id: int,
        reason: str,
    ) -> AdminUserView:
        user = await session.get(User, user_id)
        if user is None:
            raise AppError("not_found", "Пользователь не найден", 404)
        if not user.is_blocked:
            user.is_blocked = True
            user.block_reason = reason
            await record_audit(
                self._ctx,
                session,
                actor,
                "user_blocked",
                "user",
                str(user.id),
                {"reason": reason},
            )
            await session.commit()
            await self._ctx.bus.publish(UserBlocked(user_id=user.id))
        return self._user_view(user)

    async def unblock_user(self, session: AsyncSession, actor: Actor, user_id: int) -> AdminUserView:
        user = await session.get(User, user_id)
        if user is None:
            raise AppError("not_found", "Пользователь не найден", 404)
        if user.is_blocked:
            user.is_blocked = False
            user.block_reason = None
            await record_audit(self._ctx, session, actor, "user_unblocked", "user", str(user.id))
            await session.commit()
            await self._ctx.bus.publish(UserUnblocked(user_id=user.id))
        return self._user_view(user)

    async def list_donations(
        self,
        session: AsyncSession,
        cursor: str | None,
        limit: int,
    ) -> AdminDonationPage:
        cursor_id = parse_cursor(cursor)
        recipient = aliased(User)
        statement = (
            select(Donation, User, Gift, recipient)
            .join(User, Donation.user_id == User.id)
            .outerjoin(Gift, Gift.donation_id == Donation.id)
            .outerjoin(recipient, Gift.recipient_id == recipient.id)
            .order_by(Donation.id.desc())
            .limit(limit + 1)
        )
        if cursor_id is not None:
            statement = statement.where(Donation.id < cursor_id)
        rows = (await session.execute(statement)).all()
        page_rows = rows[:limit]
        next_cursor = str(page_rows[-1][0].id) if len(rows) > limit and page_rows else None
        items = [
            AdminDonationItem(
                id=donation.id,
                user=AdminUserRef(id=donor.id, nickname=donor.nickname, public_id=donor.public_id),
                amount_minor=donation.amount_minor,
                message=donation.message,
                points=donation.points,
                created_at=ensure_utc(donation.created_at),
                gift=AdminGiftRef(
                    id=gift.id,
                    status=gift.status,
                    recipient_public_id=recipient_user.public_id if recipient_user is not None else None,
                )
                if gift is not None
                else None,
            )
            for donation, donor, gift, recipient_user in page_rows
        ]
        return AdminDonationPage(items=items, next_cursor=next_cursor)

    async def get_config(self, session: AsyncSession) -> AdminConfigView:
        config = await get_config(session)
        return self._config_view(config)

    async def update_config(
        self,
        session: AsyncSession,
        actor: Actor,
        payload: AdminConfigUpdateRequest,
    ) -> AdminConfigView:
        values = [payload.donations_start, payload.deadline, payload.reveal_at, payload.draw_at]
        if any(value.tzinfo is None for value in values):
            raise AppError("validation_failed", "Время должно быть с часовым поясом", 422)
        if not (payload.donations_start <= payload.deadline <= payload.reveal_at <= payload.draw_at):
            raise AppError(
                "validation_failed",
                "Даты должны идти по порядку: старт, дедлайн, раскрытие, розыгрыш",
                422,
            )
        if not 0 <= payload.prize_fund_share <= 1:
            raise AppError("validation_failed", "Доля призового фонда должна быть от 0 до 1", 422)
        if payload.goal_minor <= 0 or payload.min_donation_minor <= 0:
            raise AppError("validation_failed", "Цель и минимальный донат должны быть больше нуля", 422)
        config = await get_config(session, for_update=True)
        config.donations_start = ensure_utc(payload.donations_start)
        config.deadline = ensure_utc(payload.deadline)
        config.reveal_at = ensure_utc(payload.reveal_at)
        config.draw_at = ensure_utc(payload.draw_at)
        config.prize_fund_share = Decimal(str(payload.prize_fund_share))
        config.goal_minor = payload.goal_minor
        config.min_donation_minor = payload.min_donation_minor
        config.updated_at = utcnow()
        await record_audit(
            self._ctx,
            session,
            actor,
            "config_updated",
            "config",
            str(config.id),
            {
                "donations_start": config.donations_start.isoformat(),
                "deadline": config.deadline.isoformat(),
                "reveal_at": config.reveal_at.isoformat(),
                "draw_at": config.draw_at.isoformat(),
                "prize_fund_share": float(config.prize_fund_share),
                "goal_minor": config.goal_minor,
                "min_donation_minor": config.min_donation_minor,
            },
        )
        await session.commit()
        return self._config_view(config)

    async def freeze_results(self, session: AsyncSession, actor: Actor) -> FreezeResponse:
        leaderboard = self._ctx.services.find(LeaderboardContract)
        if leaderboard is None:
            raise AppError("conflict", "Модуль лидерборда выключен", 409)
        frozen_at = await leaderboard.ensure_frozen(session, actor)
        return FreezeResponse(frozen_at=frozen_at)

    async def draw(self, session: AsyncSession, actor: Actor) -> DrawResponse:
        prizes = self._ctx.services.find(PrizesContract)
        if prizes is None:
            raise AppError("conflict", "Модуль призов выключен", 409)
        outcome = await prizes.draw(session, actor, forced=True)
        return DrawResponse(draw_id=outcome.draw_id, created_at=outcome.created_at, payouts=outcome.payouts)

    async def payouts(self, session: AsyncSession) -> PayoutPage:
        prizes = self._ctx.services.find(PrizesContract)
        if prizes is None:
            raise AppError("conflict", "Модуль призов выключен", 409)
        page: PayoutPage = await prizes.payouts(session)
        return page

    def _user_view(self, user: User) -> AdminUserView:
        return AdminUserView(
            id=user.id,
            public_id=user.public_id,
            nickname=user.nickname,
            email=user.email,
            phone=user.phone,
            avatar_seed=user.avatar_seed,
            is_admin=user.is_admin,
            is_blocked=user.is_blocked,
            block_reason=user.block_reason,
            personal_points=user.personal_points,
            personal_level=user.personal_level,
            created_at=ensure_utc(user.created_at),
        )

    def _config_view(self, config: AppConfig) -> AdminConfigView:
        return AdminConfigView(
            donations_start=ensure_utc(config.donations_start),
            deadline=ensure_utc(config.deadline),
            reveal_at=ensure_utc(config.reveal_at),
            draw_at=ensure_utc(config.draw_at),
            prize_fund_share=float(config.prize_fund_share),
            goal_minor=config.goal_minor,
            min_donation_minor=config.min_donation_minor,
            updated_at=ensure_utc(config.updated_at),
        )
