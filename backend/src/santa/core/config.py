from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.schemas import Phase
from santa.models import AppConfig, Draw, ResultsSnapshot

DEFAULT_DONATIONS_START = datetime(2026, 12, 1, tzinfo=UTC)
DEFAULT_DEADLINE = datetime(2027, 1, 11, 23, 59, tzinfo=UTC)
DEFAULT_REVEAL_AT = DEFAULT_DEADLINE
DEFAULT_DRAW_AT = datetime(2027, 1, 12, tzinfo=UTC)
DEFAULT_PRIZE_FUND_SHARE = 0.30
DEFAULT_GOAL_MINOR = 100_000_000
DEFAULT_MIN_DONATION_MINOR = 100
CONFIG_ID = 1


async def get_config(session: AsyncSession, *, for_update: bool = False) -> AppConfig:
    statement = select(AppConfig).where(AppConfig.id == CONFIG_ID)
    if for_update:
        statement = statement.with_for_update()
    config = await session.scalar(statement)
    if config is None:
        config = AppConfig(
            id=CONFIG_ID,
            donations_start=DEFAULT_DONATIONS_START,
            deadline=DEFAULT_DEADLINE,
            reveal_at=DEFAULT_REVEAL_AT,
            draw_at=DEFAULT_DRAW_AT,
            prize_fund_share=DEFAULT_PRIZE_FUND_SHARE,
            goal_minor=DEFAULT_GOAL_MINOR,
            min_donation_minor=DEFAULT_MIN_DONATION_MINOR,
        )
        session.add(config)
        await session.flush()
    return config


async def resolve_phase(session: AsyncSession, config: AppConfig, now: datetime) -> tuple[Phase, datetime | None]:
    draw_exists = await session.scalar(select(Draw.id).limit(1))
    frozen_at = await session.scalar(select(ResultsSnapshot.frozen_at).where(ResultsSnapshot.id == CONFIG_ID))
    if draw_exists is not None:
        return "drawn", frozen_at
    if frozen_at is not None or now >= config.deadline:
        return "frozen", frozen_at
    if now < config.donations_start:
        return "before_start", frozen_at
    return "active", frozen_at
