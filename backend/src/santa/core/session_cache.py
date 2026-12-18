import time
from collections.abc import Callable
from dataclasses import dataclass

from santa.modules.cms.client import CmsUser


@dataclass(frozen=True)
class _Entry:
    user: CmsUser
    expires_at: float


class CmsSessionCache:
    def __init__(self, ttl_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._entries: dict[str, _Entry] = {}

    def get(self, key: str) -> CmsUser | None:
        if self._ttl <= 0:
            return None
        entry = self._entries.get(key)
        if entry is None:
            return None
        if entry.expires_at <= self._clock():
            self._entries.pop(key, None)
            return None
        return entry.user

    def set(self, key: str, user: CmsUser) -> None:
        if self._ttl <= 0:
            return
        self._entries[key] = _Entry(user=user, expires_at=self._clock() + self._ttl)

    def discard(self, key: str) -> None:
        self._entries.pop(key, None)
