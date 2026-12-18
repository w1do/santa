import httpx
import pytest
from conftest import PASSWORD, build_settings, create_test_app, reset_schema
from fakes import FakeCmsClient
from pydantic import ValidationError
from support import bearer, register

from santa.settings import Settings


@pytest.mark.asyncio
async def test_security_headers_and_error_shapes(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/stats")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert "strict-transport-security" not in response.headers
    missing = await client.get("/api/v1/unknown")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
    assert "traceback" not in missing.text.lower()
    invalid_query = await client.get("/api/v1/feed", params={"limit": "not-a-number"})
    assert invalid_query.status_code == 422
    assert invalid_query.json()["error"]["code"] == "validation_failed"
    assert "Traceback" not in invalid_query.text
    invalid_method = await client.put("/api/v1/stats")
    assert invalid_method.status_code in (404, 405)
    assert set(invalid_method.json()["error"]) == {"code", "message", "details"}


@pytest.mark.asyncio
async def test_cors_uses_configured_origins(app: object, client: httpx.AsyncClient) -> None:
    allowed = await client.options(
        "/api/v1/stats",
        headers={"Origin": "http://localhost:3300", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3300"
    blocked = await client.options(
        "/api/v1/stats",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in blocked.headers
    preflight = await client.options(
        "/api/v1/donations",
        headers={
            "Origin": "http://localhost:3300",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,x-csrf-token,idempotency-key",
        },
    )
    assert preflight.status_code == 200
    assert "x-csrf-token" in preflight.headers.get("access-control-allow-headers", "").lower()


@pytest.mark.asyncio
async def test_sql_injection_attempts_are_parameterized(client: httpx.AsyncClient) -> None:
    await register(client, "SqlSafe", "sql@example.com")
    login_attempt = await client.post(
        "/api/v1/auth/login",
        json={"email": "'OR'1'='1'--@x.com", "password": PASSWORD},
    )
    assert login_attempt.status_code == 401
    feed_attempt = await client.get("/api/v1/feed", params={"cursor": "1 OR 1=1"})
    assert feed_attempt.status_code == 422
    board_attempt = await client.get(
        "/api/v1/leaderboard",
        params={"board": "amount; DROP TABLE users;--"},
    )
    assert board_attempt.status_code == 422
    registered = await register(client, "x');DROP--", "safe@example.com")
    me = await client.get("/api/v1/me", headers=bearer(str(registered["session_token"])))
    assert me.status_code == 200


def test_settings_reject_unsafe_values() -> None:
    base = {"mcp_token": "test-token-0123456789", "env": "dev"}
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **base, enabled_modules=["accounts", "unknown_module"])
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **base, cors_origins=["*"])
    with pytest.raises(ValidationError):
        Settings(_env_file=None, mcp_token="short", env="dev")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, mcp_token="test-token-0123456789", env="staging")
    assert Settings.model_fields["env"].default == "prod"


@pytest.mark.asyncio
async def test_hsts_header_enabled_by_settings() -> None:
    settings = build_settings()
    settings.hsts = True
    await reset_schema(settings)
    application = create_test_app(settings, FakeCmsClient())
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
            response = await http_client.get("/api/v1/stats")
            assert response.status_code == 200
            assert response.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
            assert response.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"


@pytest.mark.asyncio
async def test_request_body_limit_returns_413() -> None:
    settings = build_settings()
    settings.max_body_bytes = 64
    await reset_schema(settings)
    application = create_test_app(settings, FakeCmsClient())
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
            response = await http_client.post(
                "/api/v1/auth/login",
                json={"email": "large@example.com", "password": "x" * 200},
            )
            assert response.status_code == 413
            assert response.json()["error"]["code"] == "payload_too_large"
            assert response.json()["error"]["details"]["max_bytes"] == 64
            small = await http_client.post(
                "/api/v1/auth/login",
                json={"email": "a@b.ru", "password": "p"},
            )
            assert small.status_code != 413

            async def chunks() -> object:
                yield b'{"email": "large@example.com", '
                yield b'"password": "' + b"x" * 200 + b'"}'

            chunked = await http_client.post(
                "/api/v1/auth/login",
                content=chunks(),
                headers={"content-type": "application/json"},
            )
            assert chunked.status_code == 413
            assert chunked.json()["error"]["code"] == "payload_too_large"


@pytest.mark.asyncio
async def test_public_endpoints_rate_limited_per_ip() -> None:
    settings = build_settings()
    settings.rate_limit_public_per_minute = 1
    await reset_schema(settings)
    application = create_test_app(settings, FakeCmsClient())
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
            first = await http_client.get("/api/v1/feed")
            assert first.status_code == 200
            second = await http_client.get("/api/v1/feed")
            assert second.status_code == 429
            assert second.json()["error"]["code"] == "rate_limited"
            assert second.headers["retry-after"] == "60"


@pytest.mark.asyncio
async def test_prod_settings_require_cms_and_return_url() -> None:
    from test_ratelimit import prod_settings

    valid = prod_settings()
    assert valid.cms_api == "https://cms.example"
    for override in (
        {"cms_api": None},
        {"cms_id": None},
        {"cms_api_key": None},
        {"cms_token_key": None},
        {"payment_return_url": None},
    ):
        with pytest.raises(ValidationError):
            prod_settings(**override)


def test_fake_cms_forbidden_in_prod() -> None:
    from test_ratelimit import prod_settings

    with pytest.raises(ValidationError, match="SANTA_CMS_FAKE"):
        prod_settings(cms_fake=True)
