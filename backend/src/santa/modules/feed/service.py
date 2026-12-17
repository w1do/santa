from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from santa.core.app import AppContext
from santa.core.config import get_config
from santa.core.errors import AppError
from santa.core.levels import personal_level_by_number
from santa.core.pagination import parse_cursor
from santa.core.schemas import (
    FeedItem,
    FeedPage,
    FeedRecipient,
    GiftDetail,
    UserBrief,
)
from santa.core.time import ensure_utc, utcnow
from santa.models import Gift, User


class FeedService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def page(self, session: AsyncSession, cursor: str | None, limit: int) -> FeedPage:
        cursor_id = parse_cursor(cursor)
        revealed = await self._revealed(session)
        donor = aliased(User)
        recipient = aliased(User)
        statement = (
            select(Gift, donor, recipient)
            .join(donor, Gift.donor_id == donor.id)
            .outerjoin(recipient, Gift.recipient_id == recipient.id)
            .order_by(Gift.id.desc())
            .limit(limit + 1)
        )
        if cursor_id is not None:
            statement = statement.where(Gift.id < cursor_id)
        rows = (await session.execute(statement)).all()
        page_rows = rows[:limit]
        next_cursor = str(page_rows[-1][0].id) if len(rows) > limit and page_rows else None
        items = [
            self._feed_item(gift, donor_user, recipient_user if revealed else None)
            for gift, donor_user, recipient_user in page_rows
        ]
        return FeedPage(items=items, next_cursor=next_cursor)

    async def item(self, session: AsyncSession, gift_id: int) -> FeedItem | None:
        revealed = await self._revealed(session)
        donor = aliased(User)
        recipient = aliased(User)
        statement = (
            select(Gift, donor, recipient)
            .join(donor, Gift.donor_id == donor.id)
            .outerjoin(recipient, Gift.recipient_id == recipient.id)
            .where(Gift.id == gift_id)
        )
        row = (await session.execute(statement)).first()
        if row is None:
            return None
        gift, donor_user, recipient_user = row
        return self._feed_item(gift, donor_user, recipient_user if revealed else None)

    async def gift_detail(self, session: AsyncSession, user: User, gift_id: int) -> GiftDetail:
        revealed = await self._revealed(session)
        donor = aliased(User)
        recipient = aliased(User)
        statement = (
            select(Gift, donor, recipient)
            .join(donor, Gift.donor_id == donor.id)
            .outerjoin(recipient, Gift.recipient_id == recipient.id)
            .where(Gift.id == gift_id)
        )
        row = (await session.execute(statement)).first()
        if row is None:
            raise AppError("not_found", "Подарок не найден", 404)
        gift, donor_user, recipient_user = row
        if user.id not in (gift.donor_id, gift.recipient_id):
            raise AppError("forbidden", "Подарок недоступен", 403)
        show_donor = user.id == gift.donor_id or revealed
        show_recipient = user.id == gift.recipient_id or revealed
        return GiftDetail(
            id=gift.id,
            amount_minor=gift.amount_minor,
            message=gift.message,
            status=gift.status,
            created_at=ensure_utc(gift.created_at),
            donor=self._brief(donor_user) if show_donor else None,
            recipient=self._brief(recipient_user) if show_recipient and recipient_user is not None else None,
            revealed=revealed,
        )

    async def _revealed(self, session: AsyncSession) -> bool:
        config = await get_config(session)
        return utcnow() >= ensure_utc(config.reveal_at)

    def _brief(self, user: User) -> UserBrief:
        return UserBrief(
            nickname=user.nickname,
            public_id=user.public_id,
            avatar_seed=user.avatar_seed,
            level=user.personal_level,
            badge=personal_level_by_number(user.personal_level).name,
        )

    def _feed_item(self, gift: Gift, donor_user: User, recipient_user: User | None) -> FeedItem:
        recipient = None
        if recipient_user is not None:
            recipient = FeedRecipient(
                nickname=recipient_user.nickname,
                public_id=recipient_user.public_id,
                avatar_seed=recipient_user.avatar_seed,
            )
        return FeedItem(
            id=gift.id,
            donor=self._brief(donor_user),
            recipient=recipient,
            amount_minor=gift.amount_minor,
            message=gift.message,
            created_at=ensure_utc(gift.created_at),
        )
