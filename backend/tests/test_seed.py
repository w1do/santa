import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from support import admin_headers

from santa.core.queries import find_user_by_reference
from santa.models import Donation, Gift, User
from santa.seed import DEMO_MESSAGES, DEMO_NICKNAMES, seed_admin_contacts, seed_demo


@pytest.mark.asyncio
async def test_demo_seed_is_idempotent_and_reaches_atmosphere_level(
    app: FastAPI,
    client: httpx.AsyncClient,
) -> None:
    ctx = app.state.ctx
    first = await seed_demo(ctx)
    assert first["users_created"] == len(DEMO_NICKNAMES)
    assert first["donations_created"] == 51
    second = await seed_demo(ctx)
    assert second["users_created"] == 0
    assert second["donations_created"] == 0
    async with ctx.session_factory() as session:
        users_total = await session.scalar(select(func.count(User.id)))
        donations_total = await session.scalar(select(func.count(Donation.id)))
        gifts_total = await session.scalar(select(func.count(Gift.id)))
        demo_users = list(await session.scalars(select(User).where(User.nickname.in_(DEMO_NICKNAMES))))
        admin = await find_user_by_reference(session, "admin@santa.local")
        assert users_total == len(DEMO_NICKNAMES)
        assert donations_total == 51
        assert gifts_total == 51
        assert admin is None
        assert len(demo_users) == len(DEMO_NICKNAMES)
        assert all(user.contact_verified_at is not None for user in demo_users)
        assert all(user.is_admin is False for user in demo_users)
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["gifts_count"] == 51
    assert stats["donors_count"] == 15
    assert stats["collected_minor"] == 4_350_000
    assert stats["atmosphere"]["level"] in (2, 3)
    board = (await client.get("/api/v1/leaderboard", params={"board": "amount", "limit": 10})).json()
    assert len(board["items"]) == 10
    feed = (await client.get("/api/v1/feed", params={"limit": 5})).json()
    assert len(feed["items"]) == 5
    assert feed["items"][0]["message"] in DEMO_MESSAGES
    admin_headers_value = await admin_headers(client, app)
    audit = await client.get("/api/v1/admin/audit", params={"limit": 5}, headers=admin_headers_value)
    assert audit.status_code == 200


@pytest.mark.asyncio
async def test_seed_refuses_prod_environment(app: FastAPI) -> None:
    app.state.ctx.settings.env = "prod"
    with pytest.raises(RuntimeError):
        await seed_demo(app.state.ctx)


@pytest.mark.asyncio
async def test_seed_requires_explicit_admin_contact(app: FastAPI) -> None:
    ctx = app.state.ctx
    ctx.settings.admin_contacts = []
    ctx.settings.demo_admin_contact = None
    with pytest.raises(RuntimeError, match="явный контакт"):
        await seed_demo(ctx)
    ctx.settings.admin_contacts = ["admin@santa.local"]
    with pytest.raises(RuntimeError, match="запрещён"):
        await seed_demo(ctx)
    ctx.settings.admin_contacts = []
    ctx.settings.demo_admin_contact = "ADMIN@SANTA.LOCAL"
    with pytest.raises(RuntimeError, match="запрещён"):
        await seed_demo(ctx)
    with pytest.raises(RuntimeError):
        seed_admin_contacts(ctx.settings)


@pytest.mark.asyncio
async def test_seed_marks_users_verified_and_promotes_explicit_admin(app: FastAPI) -> None:
    ctx = app.state.ctx
    ctx.settings.demo_admin_contact = "demo1@santa.local"
    await seed_demo(ctx)
    async with ctx.session_factory() as session:
        admin = await find_user_by_reference(session, "demo1@santa.local")
        assert admin is not None
        assert admin.contact_verified_at is not None
        assert admin.is_admin is True
        other = await find_user_by_reference(session, "demo2@santa.local")
        assert other is not None
        assert other.contact_verified_at is not None
        assert other.is_admin is False
