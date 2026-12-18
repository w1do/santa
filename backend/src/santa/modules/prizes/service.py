from decimal import Decimal
from typing import Any, cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.audit import record_audit
from santa.core.config import CONFIG_ID, get_config
from santa.core.contracts import Actor, DrawOutcome, LeaderboardContract
from santa.core.errors import AppError
from santa.core.events import DrawCompleted
from santa.core.schemas import DrawInfo, PayoutItem, PayoutPage, PayoutUser
from santa.core.time import ensure_utc, utcnow
from santa.models import Donation, Draw, Payout, User

SHARE_SCALE = 100_000
PRIZE_SHARE_BP: dict[int, int] = {1: 40_000, 2: 20_000, 3: 10_000}
_REST_BP = 30_000
_REST_RANKS = range(4, 11)
_REST_BASE, _REST_REMAINDER = divmod(_REST_BP, len(_REST_RANKS))
for _offset, _rank in enumerate(_REST_RANKS):
    PRIZE_SHARE_BP[_rank] = _REST_BASE + (1 if _offset < _REST_REMAINDER else 0)


def _prize_share(rank: int) -> Decimal:
    return Decimal(PRIZE_SHARE_BP[rank]) / Decimal(SHARE_SCALE)


def _allocate_amounts(total: int, weights: list[int]) -> list[int]:
    total_weight = sum(weights)
    if not weights or total <= 0 or total_weight <= 0:
        return [0 for _ in weights]
    amounts: list[int] = []
    remainders: list[tuple[int, int]] = []
    for index, weight in enumerate(weights):
        raw = total * weight
        amounts.append(raw // total_weight)
        remainders.append((raw % total_weight, -index))
    leftover = total - sum(amounts)
    for _, negative_index in sorted(remainders, reverse=True)[:leftover]:
        amounts[-negative_index] += 1
    return amounts


class PrizesService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def draw(self, session: AsyncSession, actor: Actor, forced: bool) -> DrawOutcome:
        config = await get_config(session, for_update=True)
        now = utcnow()
        if not forced and now < ensure_utc(config.draw_at):
            raise AppError("conflict", "Время розыгрыша не наступило", 409)
        existing = await session.scalar(select(Draw.id).limit(1))
        if existing is not None:
            raise AppError("already_drawn", "Розыгрыш уже проведён", 409)
        leaderboard = self._ctx.services.find(LeaderboardContract)
        if leaderboard is None:
            raise AppError("conflict", "Модуль лидерборда выключен", 409)
        snapshot = await leaderboard.snapshot(session)
        if snapshot is None:
            await leaderboard.ensure_frozen(session, actor)
            snapshot = await leaderboard.snapshot(session)
            if snapshot is None:
                raise AppError("internal", "Снимок результатов не создан", 500)
            config = await get_config(session, for_update=True)
        _, boards = snapshot
        prize_entries = boards.get("santa_index", [])
        pool = await session.scalar(select(func.coalesce(func.sum(Donation.amount_minor), 0)))
        total_pool = int(pool or 0)
        fund_minor = int(Decimal(total_pool) * Decimal(config.prize_fund_share))
        draw = Draw(snapshot_id=CONFIG_ID, total_pool_minor=total_pool, fund_minor=fund_minor, created_at=now)
        session.add(draw)
        await session.flush()
        ranked_public_ids: list[tuple[int, str]] = []
        for rank, entry in enumerate(prize_entries[:10], start=1):
            if rank not in PRIZE_SHARE_BP:
                continue
            public_id = self._entry_public_id(entry)
            if public_id is None:
                continue
            ranked_public_ids.append((rank, public_id))
        users_by_public_id: dict[str, User] = {}
        if ranked_public_ids:
            public_ids = [public_id for _, public_id in ranked_public_ids]
            users = await session.scalars(select(User).where(User.public_id.in_(public_ids)))
            users_by_public_id = {user.public_id: user for user in users}
        winners = [
            (rank, users_by_public_id[public_id])
            for rank, public_id in ranked_public_ids
            if public_id in users_by_public_id
        ]
        amounts = _allocate_amounts(fund_minor, [PRIZE_SHARE_BP[rank] for rank, _ in winners])
        payout_pairs: list[tuple[Payout, User]] = []
        for (rank, user), amount_minor in zip(winners, amounts, strict=True):
            payout = Payout(
                draw_id=draw.id,
                user_id=user.id,
                rank=rank,
                share=_prize_share(rank),
                amount_minor=amount_minor,
                status="mock",
                created_at=now,
            )
            session.add(payout)
            payout_pairs.append((payout, user))
        await session.flush()
        await record_audit(
            self._ctx,
            session,
            actor,
            "draw_completed",
            "draw",
            str(draw.id),
            {
                "total_pool_minor": total_pool,
                "fund_minor": fund_minor,
                "payouts": len(payout_pairs),
            },
        )
        await session.commit()
        await self._ctx.bus.publish(DrawCompleted(draw_id=draw.id))
        payouts = [
            PayoutItem(
                id=payout.id,
                draw_id=payout.draw_id,
                rank=payout.rank,
                user=PayoutUser(nickname=user.nickname, public_id=user.public_id),
                share=float(payout.share),
                amount_minor=payout.amount_minor,
                status=payout.status,
                created_at=ensure_utc(payout.created_at),
            )
            for payout, user in payout_pairs
        ]
        return DrawOutcome(draw_id=draw.id, created_at=ensure_utc(draw.created_at), payouts=payouts)

    async def draw_if_due(self, session: AsyncSession) -> bool:
        config = await get_config(session)
        if utcnow() < ensure_utc(config.draw_at):
            return False
        existing = await session.scalar(select(Draw.id).limit(1))
        if existing is not None:
            return False
        try:
            await self.draw(session, Actor("system", None), forced=True)
        except AppError as exc:
            if exc.code == "already_drawn":
                return False
            raise
        return True

    async def payouts(self, session: AsyncSession) -> PayoutPage:
        draw = await session.scalar(select(Draw).order_by(Draw.id.desc()).limit(1))
        if draw is None:
            return PayoutPage(items=[], draw=None)
        statement = (
            select(Payout, User)
            .join(User, Payout.user_id == User.id)
            .where(Payout.draw_id == draw.id)
            .order_by(Payout.rank)
        )
        rows = (await session.execute(statement)).all()
        items = [
            PayoutItem(
                id=payout.id,
                draw_id=payout.draw_id,
                rank=payout.rank,
                user=PayoutUser(nickname=user.nickname, public_id=user.public_id),
                share=float(payout.share),
                amount_minor=payout.amount_minor,
                status=payout.status,
                created_at=ensure_utc(payout.created_at),
            )
            for payout, user in rows
        ]
        draw_info = DrawInfo(
            id=draw.id,
            total_pool_minor=draw.total_pool_minor,
            fund_minor=draw.fund_minor,
            created_at=ensure_utc(draw.created_at),
        )
        return PayoutPage(items=items, draw=draw_info)

    def _entry_public_id(self, entry: Any) -> str | None:
        if not isinstance(entry, dict):
            return None
        user_data = cast(dict[str, Any], entry).get("user")
        if not isinstance(user_data, dict):
            return None
        public_id = cast(dict[str, Any], user_data).get("public_id")
        if not isinstance(public_id, str):
            return None
        return public_id
