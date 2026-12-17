import httpx
import pytest
from conftest import build_settings, reset_schema
from pydantic import ValidationError
from support import bearer, register

from santa.main import create_app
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
            "Access-Control-Request-Headers": "authorization,x-csrf-token",
        },
    )
    assert preflight.status_code == 200
    assert "x-csrf-token" in preflight.headers.get("access-control-allow-headers", "").lower()


@pytest.mark.asyncio
async def test_sql_injection_attempts_are_parameterized(client: httpx.AsyncClient) -> None:
    await register(client, "SqlSafe", "sql@example.com")
    login_attempt = await client.post(
        "/api/v1/auth/login",
        json={"email": "'OR'1'='1'--@x.com"},
    )
    assert login_attempt.status_code == 404
    assert login_attempt.json()["error"]["code"] == "not_found"
    feed_attempt = await client.get("/api/v1/feed", params={"cursor": "1 OR 1=1"})
    assert feed_attempt.status_code == 422
    board_attempt = await client.get(
        "/api/v1/leaderboard",
        params={"board": "amount; DROP TABLE users;--"},
    )
    assert board_attempt.status_code == 422
    register_attempt = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "x');DROP--", "email": "safe@example.com"},
    )
    assert register_attempt.status_code == 201
    me = await client.get(
        "/api/v1/me",
        headers=bearer(register_attempt.json()["session_token"]),
    )
    assert me.status_code == 200


def test_settings_reject_unsafe_values() -> None:
    base = {"mcp_token": "test-token-0123456789"}
    with pytest.raises(ValidationError):
        Settings(**base, enabled_modules=["accounts", "unknown_module"])
    with pytest.raises(ValidationError):
        Settings(**base, cors_origins=["*"])
    with pytest.raises(ValidationError):
        Settings(mcp_token="short")


@pytest.mark.asyncio
async def test_hsts_header_enabled_by_settings() -> None:
    settings = build_settings()
    settings.hsts = True
    await reset_schema(settings)
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
            response = await http_client.get("/api/v1/stats")
            assert response.status_code == 200
            assert response.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
            assert response.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
