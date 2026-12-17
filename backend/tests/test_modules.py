import httpx
import pytest
from conftest import build_settings, reset_schema
from fastapi import FastAPI
from support import bearer, register

from santa.core.contracts import DonationsContract, PrizesContract
from santa.main import create_app


@pytest.mark.asyncio
async def test_disabled_modules_do_not_break_the_rest() -> None:
    settings = build_settings()
    settings.enabled_modules = [
        "accounts",
        "atmosphere",
        "audit",
        "feed",
        "leaderboard",
        "realtime",
    ]
    await reset_schema(settings)
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            registered = await register(client, "Partial", "partial@example.com")
            token = registered["session_token"]
            assert (await client.get("/api/v1/stats")).status_code == 200
            assert (await client.get("/api/v1/feed")).status_code == 200
            assert (await client.get("/api/v1/leaderboard")).status_code == 200
            me = await client.get("/api/v1/me", headers=bearer(token))
            assert me.status_code == 200
            assert (await client.post("/api/v1/auth/logout", headers=bearer(token))).status_code == 204
            missing_donations = await client.post(
                "/api/v1/donations",
                json={"amount_minor": 1000},
                headers=bearer(token),
            )
            assert missing_donations.status_code in (401, 404)
            missing_admin = await client.get("/api/v1/admin/config")
            assert missing_admin.status_code == 404
    assert application.state.ctx.services.find(DonationsContract) is None
    assert application.state.ctx.services.find(PrizesContract) is None


@pytest.mark.asyncio
async def test_admin_without_audit_module_returns_404_for_audit(app: FastAPI) -> None:
    settings = build_settings()
    settings.enabled_modules = ["accounts", "payments", "donations", "leaderboard", "prizes", "admin"]
    await reset_schema(settings)
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            assert (await client.get("/api/v1/stats")).status_code == 404
            assert (await client.get("/api/v1/feed")).status_code == 404
            assert (await client.get("/api/v1/leaderboard")).status_code == 200
            registered = await register(client, "AdminLite", "admin@santa.local")
            from support import promote_admin

            await promote_admin(application, "admin@santa.local")
            headers = bearer(registered["session_token"])
            config = await client.get("/api/v1/admin/config", headers=headers)
            assert config.status_code == 200
            audit = await client.get("/api/v1/admin/audit", headers=headers)
            assert audit.status_code == 404
