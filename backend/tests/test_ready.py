import httpx
import pytest
from conftest import build_settings, create_test_app, reset_schema
from fakes import FakeCmsClient

import santa.main

UNAVAILABLE_DATABASE_URL = "postgresql+asyncpg://santa:santa@127.0.0.1:5999/unavailable"


class FakePingRedis:
    def __init__(self, *, fail: bool) -> None:
        self.fail = fail
        self.pinged = False
        self.closed = False

    async def ping(self) -> bool:
        self.pinged = True
        if self.fail:
            raise ConnectionError("redis unavailable")
        return True

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_ready_checks_database_and_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = build_settings()
    settings.redis_url = "redis://redis:6379/0"
    await reset_schema(settings)
    redis = FakePingRedis(fail=False)
    monkeypatch.setattr(santa.main.Redis, "from_url", staticmethod(lambda *args, **kwargs: redis))
    application = create_test_app(settings, FakeCmsClient())
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert redis.pinged
    assert redis.closed


@pytest.mark.asyncio
async def test_ready_returns_503_when_redis_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = build_settings()
    settings.redis_url = "redis://redis:6379/0"
    await reset_schema(settings)
    redis = FakePingRedis(fail=True)
    monkeypatch.setattr(santa.main.Redis, "from_url", staticmethod(lambda *args, **kwargs: redis))
    application = create_test_app(settings, FakeCmsClient())
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "not_ready",
            "message": "Сервис не готов",
            "details": {"checks": {"database": "ok", "redis": "unavailable"}},
        }
    }
    assert redis.closed


@pytest.mark.asyncio
async def test_ready_returns_503_when_database_unavailable() -> None:
    settings = build_settings()
    await reset_schema(settings)
    settings.database_url = UNAVAILABLE_DATABASE_URL
    application = create_test_app(settings, FakeCmsClient())
    application.state.ctx.startup_hooks.clear()
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/ready")
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "not_ready"
    assert error["details"] == {"checks": {"database": "unavailable"}}


@pytest.mark.asyncio
async def test_ready_skips_redis_when_not_configured() -> None:
    settings = build_settings()
    assert settings.redis_url is None
    await reset_schema(settings)
    application = create_test_app(settings, FakeCmsClient())
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
