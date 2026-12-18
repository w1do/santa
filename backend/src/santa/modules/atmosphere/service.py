from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.config import get_config, resolve_phase
from santa.core.contracts import AtmosphereAward, UserAtmosphereProfile
from santa.core.levels import (
    GLOBAL_LEVELS,
    PERSONAL_LEVELS,
    atmosphere_points,
    global_level_by_number,
    global_level_for,
    next_global_level,
    next_personal_level,
    personal_level_by_number,
    personal_level_for,
)
from santa.core.schemas import AtmosphereStats, DatesView, StatsView
from santa.core.time import ensure_utc, utcnow
from santa.models import AtmosphereState, Donation, Gift, User

STATE_ID = 1


class AtmosphereService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def state(self, session: AsyncSession, *, for_update: bool = False) -> AtmosphereState:
        statement = select(AtmosphereState).where(AtmosphereState.id == STATE_ID)
        if for_update:
            statement = statement.with_for_update()
        state = await session.scalar(statement)
        if state is None:
            await session.execute(
                insert(AtmosphereState)
                .values(id=STATE_ID, total_points=0.0, current_level=1, updated_at=utcnow())
                .on_conflict_do_nothing(index_elements=[AtmosphereState.id])
            )
            state = await session.scalar(statement)
            if state is None:
                raise RuntimeError("Строка атмосферы не создана")
        return state

    async def award(self, session: AsyncSession, user: User, amount_minor: int) -> AtmosphereAward:
        points_added = atmosphere_points(amount_minor)
        now = utcnow()
        await session.execute(
            insert(AtmosphereState)
            .values(id=STATE_ID, total_points=0.0, current_level=1, updated_at=now)
            .on_conflict_do_nothing(index_elements=[AtmosphereState.id])
        )
        total_points, level_before = (
            await session.execute(
                update(AtmosphereState)
                .where(AtmosphereState.id == STATE_ID)
                .values(total_points=AtmosphereState.total_points + points_added, updated_at=now)
                .returning(AtmosphereState.total_points, AtmosphereState.current_level)
            )
        ).one()
        computed = global_level_for(float(total_points)).number
        level_after = max(level_before, computed)
        if level_after != level_before:
            await session.execute(
                update(AtmosphereState).where(AtmosphereState.id == STATE_ID).values(current_level=level_after)
            )
        personal_points, personal_before = (
            await session.execute(
                update(User)
                .where(User.id == user.id)
                .values(personal_points=User.personal_points + points_added)
                .returning(User.personal_points, User.personal_level)
            )
        ).one()
        personal_computed = personal_level_for(float(personal_points)).number
        personal_after = max(personal_before, personal_computed)
        if personal_after != personal_before:
            await session.execute(update(User).where(User.id == user.id).values(personal_level=personal_after))
        await session.refresh(user)
        global_level = global_level_by_number(level_after)
        personal_level = personal_level_by_number(personal_after)
        return AtmosphereAward(
            points_added=points_added,
            global_level_up=level_after > level_before,
            global_level=global_level.number,
            global_level_name=global_level.name,
            global_bonus=global_level.bonus,
            personal_level_up=personal_after > personal_before,
            personal_level=personal_after,
            personal_badge=personal_level.name,
        )

    async def profile(self, session: AsyncSession, user: User) -> UserAtmosphereProfile:
        state = await self.state(session)
        global_level = global_level_by_number(state.current_level)
        personal = personal_level_by_number(user.personal_level)
        next_personal = next_personal_level(user.personal_level)
        active_count = await session.scalar(select(func.count(User.id)).where(User.is_blocked.is_(False)))
        base_chance = 1.0 / active_count if active_count else 0.0
        multiplier = (1.0 + global_level.bonus) * personal.mult
        return UserAtmosphereProfile(
            points=user.personal_points,
            level=personal.number,
            level_name=personal.name,
            badge=personal.name,
            personal_mult=personal.mult,
            next_level_points=next_personal.threshold if next_personal is not None else None,
            tickets=user.personal_points * multiplier,
            chance=min(1.0, base_chance * multiplier),
        )

    async def stats(self, session: AsyncSession) -> StatsView:
        config = await get_config(session)
        state = await self.state(session)
        now = utcnow()
        level = global_level_by_number(state.current_level)
        next_level = next_global_level(state.current_level)
        if next_level is not None and next_level.threshold > level.threshold:
            progress = (state.total_points - level.threshold) / (next_level.threshold - level.threshold)
            progress = max(0.0, min(1.0, progress))
        else:
            progress = 1.0
        collected = await session.scalar(select(func.coalesce(func.sum(Donation.amount_minor), 0)))
        donors_count = await session.scalar(select(func.count(func.distinct(Donation.user_id))))
        gifts_count = await session.scalar(select(func.count(Gift.id)))
        phase, _ = await resolve_phase(session, config, now)
        return StatsView(
            collected_minor=int(collected or 0),
            goal_minor=config.goal_minor,
            min_donation_minor=config.min_donation_minor,
            donors_count=int(donors_count or 0),
            gifts_count=int(gifts_count or 0),
            online=self._ctx.hub.online,
            atmosphere=AtmosphereStats(
                points=state.total_points,
                level=level.number,
                level_name=level.name,
                global_bonus=level.bonus,
                current_threshold=level.threshold,
                next_threshold=next_level.threshold if next_level is not None else None,
                progress=progress,
            ),
            phase=phase,
            dates=DatesView(
                donations_start=ensure_utc(config.donations_start),
                deadline=ensure_utc(config.deadline),
                reveal_at=ensure_utc(config.reveal_at),
                draw_at=ensure_utc(config.draw_at),
            ),
            server_time=now,
        )

    def public_levels(self) -> list[dict[str, Any]]:
        return [
            {
                "scope": "global",
                "levels": [
                    {"number": number, "threshold": threshold, "name": name, "bonus": bonus}
                    for number, threshold, name, bonus in GLOBAL_LEVELS
                ],
            },
            {
                "scope": "personal",
                "levels": [
                    {"number": number, "threshold": threshold, "name": name, "personal_mult": mult}
                    for number, threshold, name, mult in PERSONAL_LEVELS
                ],
            },
        ]
