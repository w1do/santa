from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.schemas import (
    AuditPage,
    DonationConfirmView,
    FeedItem,
    FeedPage,
    GiftDetail,
    LeaderboardView,
    PayoutItem,
    PayoutPage,
    StatsView,
)
from santa.models import User


@dataclass(frozen=True)
class Actor:
    actor_type: str
    actor_id: int | None = None


@dataclass(frozen=True)
class AtmosphereAward:
    points_added: float
    global_level_up: bool
    global_level: int
    global_level_name: str
    global_bonus: float
    personal_level_up: bool
    personal_level: int
    personal_badge: str


@dataclass(frozen=True)
class UserAtmosphereProfile:
    points: float
    level: int
    level_name: str
    badge: str
    personal_mult: float
    next_level_points: float | None
    tickets: float
    chance: float


@dataclass(frozen=True)
class DrawOutcome:
    draw_id: int
    created_at: datetime
    payouts: list[PayoutItem]


class AtmosphereContract(Protocol):
    async def award(self, session: AsyncSession, user: User, amount_minor: int) -> AtmosphereAward: ...

    async def profile(self, session: AsyncSession, user: User) -> UserAtmosphereProfile: ...

    async def stats(self, session: AsyncSession) -> StatsView: ...

    def public_levels(self) -> list[dict[str, Any]]: ...


class FeedContract(Protocol):
    async def page(self, session: AsyncSession, cursor: str | None, limit: int) -> FeedPage: ...

    async def item(self, session: AsyncSession, gift_id: int) -> FeedItem | None: ...

    async def gift_detail(self, session: AsyncSession, user: User, gift_id: int) -> GiftDetail: ...


class LeaderboardContract(Protocol):
    async def view(self, session: AsyncSession, board: str, limit: int) -> LeaderboardView: ...

    async def freeze_if_due(self, session: AsyncSession) -> bool: ...

    async def ensure_frozen(self, session: AsyncSession, actor: Actor) -> datetime: ...

    async def snapshot(self, session: AsyncSession) -> tuple[datetime, dict[str, list[dict[str, Any]]]] | None: ...


class PrizesContract(Protocol):
    async def draw(self, session: AsyncSession, actor: Actor, forced: bool) -> DrawOutcome: ...

    async def draw_if_due(self, session: AsyncSession) -> bool: ...

    async def payouts(self, session: AsyncSession) -> PayoutPage: ...


class AuditContract(Protocol):
    async def record(
        self,
        session: AsyncSession,
        actor: Actor,
        action: str,
        entity_type: str | None = None,
        entity_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None: ...

    async def page(self, session: AsyncSession, cursor: str | None, limit: int) -> AuditPage: ...


@dataclass(frozen=True)
class PaymentIntentView:
    payment_id: str
    status: str
    amount_minor: int


@dataclass(frozen=True)
class PaymentWebhookOutcome:
    status: str
    payment_id: str
    user_id: int
    amount_minor: int
    message: str


class PaymentsContract(Protocol):
    async def create_payment(
        self,
        session: AsyncSession,
        user_id: int,
        amount_minor: int,
        message: str,
    ) -> PaymentIntentView: ...

    async def apply_webhook(
        self,
        session: AsyncSession,
        payment_id: str,
        status: str,
        event_id: str | None = None,
    ) -> PaymentWebhookOutcome: ...


class DonationsContract(Protocol):
    async def fulfill(
        self,
        session: AsyncSession,
        payment_id: str,
        user_id: int,
        amount_minor: int,
        message: str,
    ) -> DonationConfirmView: ...

    async def assign_pending(self, session: AsyncSession) -> int: ...

    async def reassign_from_blocked(self, session: AsyncSession, user_id: int) -> int: ...
