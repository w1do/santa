from typing import Any

import httpx
import pytest
from conftest import PASSWORD, build_settings, create_test_app, reset_schema
from fakes import FakeCmsClient
from pydantic import ValidationError
from starlette.requests import Request

from santa.api.deps import client_key
from santa.core.ratelimit import MemoryRateLimiter, RedisRateLimiter, create_rate_limiter
from santa.settings import Settings


class FakeRedis:
    def __init__(self) -> None:
        self.windows: dict[str, list[tuple[float, str]]] = {}
        self.ttls: dict[str, int] = {}
        self.now_ms = 1_000_000.0
        self.closed = False

    async def eval(self, script: str, numkeys: int, key: str, *args: Any) -> int:
        window_ms = int(args[0])
        limit = int(args[1])
        member = str(args[2])
        entries = [(score, name) for score, name in self.windows.get(key, []) if score > self.now_ms - window_ms]
        if len(entries) >= limit:
            self.windows[key] = entries
            return 0
        entries.append((self.now_ms, member))
        self.windows[key] = entries
        self.ttls[key] = window_ms
        return 1

    async def aclose(self) -> None:
        self.closed = True


class FailingRedis:
    def __init__(self) -> None:
        self.closed = False

    async def eval(self, script: str, numkeys: int, key: str, *args: Any) -> int:
        raise ConnectionError("redis unavailable")

    async def aclose(self) -> None:
        self.closed = True


def make_request(peer: str, forwarded_for: str | None = None) -> Request:
    headers: list[tuple[bytes, bytes]] = []
    if forwarded_for is not None:
        headers.append((b"x-forwarded-for", forwarded_for.encode()))
    scope: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": (peer, 1234),
        "server": ("test", 80),
    }
    return Request(scope)


def prod_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "env": "prod",
        "mcp_token": "prod-mcp-token-0123456789",
        "database_url": "postgresql+asyncpg://santa:strong-db-password@postgres:5432/santa",
        "cors_origins": ["https://santa.example"],
        "trusted_proxies": ["172.28.0.0/16"],
        "mcp_allowed_hosts": ["santa.example"],
        "mcp_scopes": ["content.read", "content.write", "payments.write", "admin", "auth"],
        "redis_url": "redis://redis:6379/0",
        "cms_api": "https://cms.example",
        "cms_id": "santa",
        "cms_api_key": "cms-secret-key",
        "cms_token_key": "x" * 32,
        "payment_return_url": "https://santa.example/return",
        "docs_enabled": False,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_client_key_ignores_forwarded_for_from_untrusted_peer() -> None:
    request = make_request("203.0.113.9", "198.51.100.7, 10.0.0.3")
    assert client_key(request, ["10.0.0.0/8"]) == "203.0.113.9"


def test_client_key_takes_rightmost_untrusted_address() -> None:
    request = make_request("10.0.0.2", "203.0.113.9, 198.51.100.7, 10.0.0.3")
    assert client_key(request, ["10.0.0.0/8"]) == "198.51.100.7"


def test_client_key_normalizes_ipv6_to_network_bucket() -> None:
    request = make_request("2001:db8:1:2::5")
    assert client_key(request, []) == "2001:db8:1:2::"
    trusted = make_request("10.0.0.2", "2001:db8:abcd:1::9")
    assert client_key(trusted, ["10.0.0.0/8"]) == "2001:db8:abcd:1::"


@pytest.mark.asyncio
async def test_clients_behind_trusted_proxy_do_not_share_limit() -> None:
    limiter = MemoryRateLimiter()
    first = make_request("10.0.0.2", "198.51.100.7")
    second = make_request("10.0.0.2", "203.0.113.9")
    first_key = client_key(first, ["10.0.0.2"])
    second_key = client_key(second, ["10.0.0.2"])
    assert first_key != second_key
    assert await limiter.allow(first_key, limit=2, window_seconds=60)
    assert await limiter.allow(first_key, limit=2, window_seconds=60)
    assert not await limiter.allow(first_key, limit=2, window_seconds=60)
    assert await limiter.allow(second_key, limit=2, window_seconds=60)
    assert await limiter.allow(second_key, limit=2, window_seconds=60)
    assert not await limiter.allow(second_key, limit=2, window_seconds=60)


@pytest.mark.asyncio
async def test_memory_limiter_window_and_reset() -> None:
    limiter = MemoryRateLimiter()
    assert await limiter.allow("auth:1.1.1.1", limit=1, window_seconds=60)
    assert not await limiter.allow("auth:1.1.1.1", limit=1, window_seconds=60)
    assert await limiter.allow("auth:1.1.1.1", limit=1, window_seconds=0.01) is False
    limiter.reset()
    assert await limiter.allow("auth:1.1.1.1", limit=1, window_seconds=60)


@pytest.mark.asyncio
async def test_redis_limiter_shares_counter_between_instances() -> None:
    fake = FakeRedis()
    first_worker = RedisRateLimiter("redis://unused", client=fake)
    second_worker = RedisRateLimiter("redis://unused", client=fake)
    assert await first_worker.allow("auth:198.51.100.7", limit=2, window_seconds=60)
    assert await second_worker.allow("auth:198.51.100.7", limit=2, window_seconds=60)
    assert not await first_worker.allow("auth:198.51.100.7", limit=2, window_seconds=60)
    assert len(fake.windows["santa:rl:auth:198.51.100.7"]) == 2
    assert fake.ttls == {"santa:rl:auth:198.51.100.7": 60000}
    assert await second_worker.allow("auth:203.0.113.9", limit=2, window_seconds=60)
    fake.now_ms += 61_000
    assert await first_worker.allow("auth:198.51.100.7", limit=2, window_seconds=60)
    await first_worker.close()
    assert fake.closed


@pytest.mark.asyncio
async def test_redis_limiter_fails_open_with_warning(capsys: pytest.CaptureFixture[str]) -> None:
    from santa.core.logs import configure_logging

    configure_logging("WARNING")
    fake = FailingRedis()
    limiter = RedisRateLimiter("redis://unused", client=fake)
    assert await limiter.allow("auth:198.51.100.7", limit=1, window_seconds=60)
    assert await limiter.allow("auth:198.51.100.7", limit=1, window_seconds=60)
    assert limiter.fail_open_count == 2
    assert "Rate limiter Redis недоступен" in capsys.readouterr().out
    await limiter.close()
    assert fake.closed


@pytest.mark.asyncio
async def test_public_endpoint_survives_redis_failure(settings: Settings) -> None:
    settings.redis_url = "redis://127.0.0.1:5999/0"
    await reset_schema(settings)
    application = create_test_app(settings, FakeCmsClient())
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/feed")
            assert response.status_code == 200
        limiter = application.state.ctx.rate_limiter
        assert isinstance(limiter, RedisRateLimiter)
        assert limiter.fail_open_count >= 1


@pytest.mark.asyncio
async def test_rate_limiter_factory_falls_back_to_memory_in_dev() -> None:
    memory = create_rate_limiter(Settings(_env_file=None, mcp_token="test-token-0123456789", env="dev", redis_url=None))
    assert isinstance(memory, MemoryRateLimiter)
    redis_limiter = create_rate_limiter(
        Settings(_env_file=None, mcp_token="test-token-0123456789", env="dev", redis_url="redis://localhost:6379/0")
    )
    assert isinstance(redis_limiter, RedisRateLimiter)
    await redis_limiter.close()


def test_prod_settings_have_env_dependent_defaults() -> None:
    dev = Settings(_env_file=None, mcp_token="test-token-0123456789", env="dev")
    assert dev.cookie_secure is False
    assert dev.hsts is False
    assert dev.docs_enabled is False
    assert dev.payment_return_url == "http://localhost:3300/donate/return"
    prod = prod_settings()
    assert prod.cookie_secure is True
    assert prod.hsts is True


@pytest.mark.parametrize(
    "override",
    [
        {"cookie_secure": False},
        {"hsts": False},
        {"cors_origins": []},
        {"trusted_proxies": []},
        {"mcp_allowed_hosts": []},
        {"mcp_scopes": []},
        {"redis_url": None},
        {"cms_api": None},
        {"cms_id": None},
        {"cms_api_key": None},
        {"cms_token_key": None},
        {"payment_return_url": None},
        {"database_url": "postgresql+asyncpg://santa:santa@postgres:5432/santa"},
        {"database_url": "postgresql+asyncpg://santa@postgres:5432/santa"},
        {"docs_enabled": True},
    ],
)
def test_prod_settings_reject_unsafe_configuration(override: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        prod_settings(**override)


def test_settings_reject_invalid_trusted_proxies() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, mcp_token="test-token-0123456789", env="dev", trusted_proxies=["not-an-address"])


@pytest.mark.asyncio
async def test_rate_limited_response_has_retry_after(settings: Settings) -> None:
    settings.rate_limit_auth_per_minute = 1
    await reset_schema(settings)
    application = create_test_app(settings, FakeCmsClient())
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            first = await client.post(
                "/api/v1/auth/register",
                json={"nickname": "Limited", "email": "limited@example.com", "password": PASSWORD},
            )
            assert first.status_code == 200
            second = await client.post(
                "/api/v1/auth/register",
                json={"nickname": "LimitedTwo", "email": "limited2@example.com", "password": PASSWORD},
            )
            assert second.status_code == 429
            assert second.json()["error"]["code"] == "rate_limited"
            assert second.headers["retry-after"] == "60"


@pytest.mark.asyncio
async def test_docs_closed_by_default_and_in_prod() -> None:
    settings = build_settings()
    settings.docs_enabled = False
    await reset_schema(settings)
    application = create_test_app(settings, FakeCmsClient())
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
                response = await client.get(path)
                assert response.status_code == 404
            stats = await client.get("/api/v1/stats")
            assert stats.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"


@pytest.mark.asyncio
async def test_docs_open_in_dev_when_enabled() -> None:
    settings = build_settings()
    settings.docs_enabled = True
    await reset_schema(settings)
    application = create_test_app(settings, FakeCmsClient())
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            docs = await client.get("/docs")
            assert docs.status_code == 200
            openapi = await client.get("/openapi.json")
            assert openapi.status_code == 200
            assert "content-security-policy" not in docs.headers
            stats = await client.get("/api/v1/stats")
            assert "content-security-policy" in stats.headers
