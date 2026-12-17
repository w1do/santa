from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, TypeVar

import structlog

EventT = TypeVar("EventT")
EventHandler = Callable[[Any], Awaitable[None]]

logger = structlog.get_logger("santa.events")


@dataclass(frozen=True)
class UserRegistered:
    user_id: int


@dataclass(frozen=True)
class UserUnblocked:
    user_id: int


@dataclass(frozen=True)
class UserBlocked:
    user_id: int


@dataclass(frozen=True)
class DonationConfirmed:
    donation_id: int
    gift_id: int
    donor_id: int
    recipient_id: int | None


@dataclass(frozen=True)
class AtmosphereLevelReached:
    level: int
    name: str
    global_bonus: float


@dataclass(frozen=True)
class ResultsFrozen:
    frozen_at: datetime


@dataclass(frozen=True)
class DrawCompleted:
    draw_id: int


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[type[Any], list[EventHandler]] = {}

    def subscribe(self, event_type: type[EventT], handler: Callable[[EventT], Awaitable[None]]) -> None:
        handlers = self._handlers.setdefault(event_type, [])
        handlers.append(handler)

    async def publish(self, event: object) -> None:
        for handler in self._handlers.get(type(event), []):
            try:
                await handler(event)
            except Exception:
                logger.exception("Обработчик события завершился ошибкой", event=type(event).__name__)
