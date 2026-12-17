from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.audit import record_audit
from santa.core.config import CONFIG_ID, get_config
from santa.core.contracts import Actor
from santa.core.errors import AppError
from santa.core.events import ResultsFrozen
from santa.core.levels import MIN_GIFTS_FOR_LEADERBOARD, personal_level_by_number
from santa.core.schemas import Board, LeaderboardItem, LeaderboardUser, LeaderboardView
from santa.core.time import ensure_utc, utcnow
from santa.models import Gift, ResultsSnapshot, User

BOARDS: tuple[str, ...] = ("amount", "count", "santa_index")
SNAPSHOT_LIMIT = 10


@dataclass(frozen=True)
class BoardEntry:
    donor_id: int
    total_minor: int
    gifts_count: int
    unique_recipients: int
    santa_index: float


class LeaderboardService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def view(self, session: AsyncSession, board: str, limit: int) -> LeaderboardView:
        if board not in BOARDS:
            raise AppError("validation_failed", "Неизвестный борд", 422)
        config = await get_config(session)
        snapshot = await session.get(ResultsSnapshot, CONFIG_ID)
        if snapshot is None and utcnow() >= ensure_utc(config.deadline):
            await self.ensure_frozen(session, Actor("system", None))
            snapshot = await session.get(ResultsSnapshot, CONFIG_ID)
        if snapshot is not None:
            raw_items = cast(list[dict[str, Any]], snapshot.boards.get(board, []))
            items = [LeaderboardItem.model_validate(entry) for entry in raw_items[:limit]]
            return LeaderboardView(
                board=cast(Board, board),
                frozen=True,
                frozen_at=ensure_utc(snapshot.frozen_at),
                items=items,
            )
        items = await self._live_board(session, board, limit)
        return LeaderboardView(board=cast(Board, board), frozen=False, frozen_at=None, items=items)

    async def freeze_if_due(self, session: AsyncSession) -> bool:
        config = await get_config(session)
        if utcnow() < ensure_utc(config.deadline):
            return False
        existing = await session.get(ResultsSnapshot, CONFIG_ID)
        if existing is not None:
            return False
        await self.ensure_frozen(session, Actor("system", None))
        return True

    async def ensure_frozen(self, session: AsyncSession, actor: Actor) -> datetime:
        await get_config(session, for_update=True)
        existing = await session.get(ResultsSnapshot, CONFIG_ID)
        if existing is not None:
            return ensure_utc(existing.frozen_at)
        now = utcnow()
        boards: dict[str, list[dict[str, Any]]] = {}
        for board in BOARDS:
            items = await self._live_board(session, board, SNAPSHOT_LIMIT)
            boards[board] = [item.model_dump(mode="json") for item in items]
        snapshot = ResultsSnapshot(id=CONFIG_ID, frozen_at=now, boards=boards)
        session.add(snapshot)
        await record_audit(
            self._ctx,
            session,
            actor,
            "results_frozen",
            "results",
            str(CONFIG_ID),
            {"frozen_at": now.isoformat()},
        )
        await session.commit()
        await self._ctx.bus.publish(ResultsFrozen(frozen_at=now))
        return now

    async def snapshot(self, session: AsyncSession) -> tuple[datetime, dict[str, list[dict[str, Any]]]] | None:
        snapshot = await session.get(ResultsSnapshot, CONFIG_ID)
        if snapshot is None:
            return None
        boards = cast(dict[str, list[dict[str, Any]]], snapshot.boards)
        return ensure_utc(snapshot.frozen_at), boards

    async def _live_board(self, session: AsyncSession, board: str, limit: int) -> list[LeaderboardItem]:
        statement = (
            select(
                Gift.donor_id,
                func.sum(Gift.amount_minor),
                func.count(Gift.id),
                func.count(func.distinct(Gift.recipient_id)),
            )
            .group_by(Gift.donor_id)
            .having(func.count(Gift.id) >= MIN_GIFTS_FOR_LEADERBOARD)
        )
        rows = (await session.execute(statement)).all()
        entries = [
            BoardEntry(
                donor_id=int(donor_id),
                total_minor=int(total_minor),
                gifts_count=int(gifts_count),
                unique_recipients=int(unique_recipients),
                santa_index=round(int(total_minor) / 100 * int(unique_recipients), 4),
            )
            for donor_id, total_minor, gifts_count, unique_recipients in rows
        ]
        self._sort(entries, board)
        top = entries[:limit]
        user_ids = [entry.donor_id for entry in top]
        users: dict[int, User] = {}
        if user_ids:
            users = {user.id: user for user in await session.scalars(select(User).where(User.id.in_(user_ids)))}
        items: list[LeaderboardItem] = []
        for rank, entry in enumerate(top, start=1):
            user = users.get(entry.donor_id)
            if user is None:
                continue
            items.append(
                LeaderboardItem(
                    rank=rank,
                    user=LeaderboardUser(
                        nickname=user.nickname,
                        public_id=user.public_id,
                        avatar_seed=user.avatar_seed,
                        badge=personal_level_by_number(user.personal_level).name,
                        level=user.personal_level,
                    ),
                    total_minor=entry.total_minor,
                    gifts_count=entry.gifts_count,
                    unique_recipients=entry.unique_recipients,
                    santa_index=entry.santa_index,
                )
            )
        return items

    def _sort(self, entries: list[BoardEntry], board: str) -> None:
        if board == "amount":
            entries.sort(key=lambda entry: (-entry.total_minor, -entry.gifts_count, entry.donor_id))
        elif board == "count":
            entries.sort(key=lambda entry: (-entry.gifts_count, -entry.total_minor, entry.donor_id))
        else:
            entries.sort(key=lambda entry: (-entry.santa_index, -entry.total_minor, entry.donor_id))

    def board_literal(self, board: str) -> Literal["amount", "count", "santa_index"]:
        if board == "count":
            return "count"
        if board == "santa_index":
            return "santa_index"
        return "amount"
