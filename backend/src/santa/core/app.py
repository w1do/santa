from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from santa.core.events import EventBus
from santa.core.hub import RealtimeHub
from santa.core.ratelimit import MemoryRateLimiter, RateLimiter
from santa.core.session_cache import CmsSessionCache
from santa.modules.cms.client import CmsClient, NullCmsClient
from santa.modules.cms.crypto import CmsTokenCipher
from santa.settings import Settings


class ServiceRegistry:
    def __init__(self) -> None:
        self._services: dict[object, object] = {}

    def provide(self, key: object, value: object) -> None:
        self._services[key] = value

    def find(self, key: object) -> Any:
        return self._services.get(key)


@dataclass
class AppContext:
    settings: Settings
    session_factory: async_sessionmaker[AsyncSession]
    services: ServiceRegistry = field(default_factory=ServiceRegistry)
    bus: EventBus = field(default_factory=EventBus)
    hub: RealtimeHub = field(default_factory=RealtimeHub)
    rate_limiter: RateLimiter = field(default_factory=MemoryRateLimiter)
    cms: CmsClient = field(default_factory=NullCmsClient)
    token_cipher: CmsTokenCipher | None = None
    cms_session_cache: CmsSessionCache = field(default_factory=lambda: CmsSessionCache(0.0))
    tasks: list[Callable[[AppContext], Awaitable[None]]] = field(default_factory=list)
    startup_hooks: list[Callable[[AppContext], Awaitable[None]]] = field(default_factory=list)
    tool_names: list[str] = field(default_factory=list)
