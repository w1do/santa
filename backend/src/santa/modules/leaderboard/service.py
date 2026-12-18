from dataclasses import dataclass
from datetime import datetime
from typing import Any, cast

from sqlalchemy import func, literal, select, union_all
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
LEADERBOARD_CACHE_KEY = "leaderboard_cache"


@dataclass(frozen=True)
class BoardEntry:
    donor_id: int
    total_minor: int
    gifts_count: int
    unique_recipients: int
    santa_index: float


@dataclass
class LeaderboardCache:
    limit: int
    boards: dict[str, list[BoardEntry]]
    users: dict[int, User]


class LeaderboardService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def view(self, session: AsyncSession, board: str, limit: int) -> LeaderboardView:
        board_name = self._validate_board(board)
        config = await get_config(session)
        snapshot = await session.get(ResultsSnapshot, CONFIG_ID)
        if snapshot is None and utcnow() >= ensure_utc(config.deadline):
            await self.ensure_frozen(session, Actor("system", None))
            snapshot = await session.get(ResultsSnapshot, CONFIG_ID)
        if snapshot is not None:
            raw_items = cast(list[dict[str, Any]], snapshot.boards.get(board_name, []))
            items = [LeaderboardItem.model_validate(entry) for entry in raw_items[:limit]]
            return LeaderboardView(
                board=board_name,
                frozen=True,
                frozen_at=ensure_utc(snapshot.frozen_at),
                items=items,
            )
        boards, users = await self._prepare(session, limit)
        items = self._items(boards[board_name], users)
        return LeaderboardView(board=board_name, frozen=False, frozen_at=None, items=items)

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
        boards, users = await self._prepare(session, SNAPSHOT_LIMIT)
        serialized: dict[str, list[dict[str, Any]]] = {}
        for board in BOARDS:
            items = self._items(boards[board], users)
            serialized[board] = [item.model_dump(mode="json") for item in items]
        snapshot = ResultsSnapshot(id=CONFIG_ID, frozen_at=now, boards=serialized)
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

    async def _prepare(
        self,
        session: AsyncSession,
        limit: int,
    ) -> tuple[dict[str, list[BoardEntry]], dict[int, User]]:
        effective_limit = max(limit, 1)
        cache = self._cache(session)
        if cache is None or cache.limit < effective_limit:
            boards = await self._fetch_boards(session, effective_limit)
            cache = LeaderboardCache(limit=effective_limit, boards=boards, users={})
            session.info[LEADERBOARD_CACHE_KEY] = cache
        users = await self._load_users(
            session,
            cache,
            [entry.donor_id for entries in cache.boards.values() for entry in entries[:effective_limit]],
        )
        return cache.boards, users

    def _cache(self, session: AsyncSession) -> LeaderboardCache | None:
        cache = session.info.get(LEADERBOARD_CACHE_KEY)
        if isinstance(cache, LeaderboardCache):
            return cache
        return None

    async def _fetch_boards(self, session: AsyncSession, limit: int) -> dict[str, list[BoardEntry]]:
        base = (
            select(
                Gift.donor_id.label("donor_id"),
                func.sum(Gift.amount_minor).label("total_minor"),
                func.count(Gift.id).label("gifts_count"),
                func.count(func.distinct(Gift.recipient_id)).label("unique_recipients"),
            )
            .group_by(Gift.donor_id)
            .having(func.count(Gift.id) >= MIN_GIFTS_FOR_LEADERBOARD)
            .cte("leaderboard_aggregate")
        )
        index_order = (base.c.total_minor * base.c.unique_recipients).desc()
        orderings = {
            "amount": (base.c.total_minor.desc(), base.c.gifts_count.desc(), base.c.donor_id.asc()),
            "count": (base.c.gifts_count.desc(), base.c.total_minor.desc(), base.c.donor_id.asc()),
            "santa_index": (index_order, base.c.total_minor.desc(), base.c.donor_id.asc()),
        }
        selects = []
        for board in BOARDS:
            ranked = select(
                base.c.donor_id,
                base.c.total_minor,
                base.c.gifts_count,
                base.c.unique_recipients,
                literal(board).label("board"),
                func.row_number().over(order_by=orderings[board]).label("position"),
            ).subquery()
            selects.append(
                select(
                    ranked.c.board,
                    ranked.c.position,
                    ranked.c.donor_id,
                    ranked.c.total_minor,
                    ranked.c.gifts_count,
                    ranked.c.unique_recipients,
                ).where(ranked.c.position <= limit)
            )
        statement = union_all(*selects)
        rows = (await session.execute(statement)).all()
        boards: dict[str, list[BoardEntry]] = {board: [] for board in BOARDS}
        sorted_rows = sorted(rows, key=lambda row: (row.board, row.position))
        for row in sorted_rows:
            boards[row.board].append(
                BoardEntry(
                    donor_id=int(row.donor_id),
                    total_minor=int(row.total_minor),
                    gifts_count=int(row.gifts_count),
                    unique_recipients=int(row.unique_recipients),
                    santa_index=round(int(row.total_minor) / 100 * int(row.unique_recipients), 4),
                )
            )
        return boards

    async def _load_users(
        self,
        session: AsyncSession,
        cache: LeaderboardCache,
        user_ids: list[int],
    ) -> dict[int, User]:
        missing = [user_id for user_id in dict.fromkeys(user_ids) if user_id not in cache.users]
        if missing:
            users = await session.scalars(select(User).where(User.id.in_(missing)))
            cache.users.update({user.id: user for user in users})
        return cache.users

    def _items(self, entries: list[BoardEntry], users: dict[int, User]) -> list[LeaderboardItem]:
        items: list[LeaderboardItem] = []
        for rank, entry in enumerate(entries, start=1):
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

    def _validate_board(self, board: str) -> Board:
        if board == "amount":
            return "amount"
        if board == "count":
            return "count"
        if board == "santa_index":
            return "santa_index"
        raise AppError("validation_failed", "Неизвестный борд", 422)
