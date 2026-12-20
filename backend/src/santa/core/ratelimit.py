import time
from collections import deque
from secrets import token_hex
from typing import Any, Protocol

import structlog
from redis.asyncio import Redis

from santa.settings import Settings

logger = structlog.get_logger("santa.ratelimit")

REDIS_KEY_PREFIX = "santa:rl:"
SLIDING_WINDOW_SCRIPT = """
local now = redis.call('TIME')
local now_ms = now[1] * 1000 + math.floor(now[2] / 1000)
local window_ms = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now_ms - window_ms)
if redis.call('ZCARD', KEYS[1]) >= limit then
  return 0
end
redis.call('ZADD', KEYS[1], now_ms, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window_ms)
return 1
"""


class RateLimiter(Protocol):
    async def allow(self, key: str, limit: int, window_seconds: float) -> bool: ...

    async def close(self) -> None: ...


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}

    async def allow(self, key: str, limit: int, window_seconds: float) -> bool:
        now = time.monotonic()
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - window_seconds:
            hits.popleft()
        if len(hits) >= limit:
            return False
        hits.append(now)
        return True

    def reset(self) -> None:
        self._hits.clear()

    async def close(self) -> None:
        return None


class RedisRateLimiter:
    def __init__(self, url: str, *, client: Any | None = None) -> None:
        self._client: Any = client if client is not None else Redis.from_url(url, decode_responses=True)
        self.fail_open_count = 0

    async def allow(self, key: str, limit: int, window_seconds: float) -> bool:
        window_ms = max(1, int(window_seconds * 1000))
        try:
            allowed = await self._client.eval(
                SLIDING_WINDOW_SCRIPT,
                1,
                f"{REDIS_KEY_PREFIX}{key}",
                window_ms,
                limit,
                token_hex(16),
            )
        except Exception as exc:
            self.fail_open_count += 1
            logger.warning("Rate limiter Redis недоступен — запрос пропущен", error_type=type(exc).__name__)
            return True
        return bool(int(allowed))

    async def close(self) -> None:
        await self._client.aclose()


def create_rate_limiter(settings: Settings) -> RateLimiter:
    if settings.redis_url:
        return RedisRateLimiter(settings.redis_url)
    logger.warning("Rate limiter работает в памяти процесса: задайте SANTA_REDIS_URL для общего лимита")
    return MemoryRateLimiter()
