import asyncio
from collections.abc import AsyncIterator
from decimal import Decimal
from uuid import uuid4

import pytest
import pytest_asyncio
from conftest import TEST_DATABASE_URL, run_alembic
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from santa.core.time import utcnow


@pytest_asyncio.fixture
async def temporary_database_url() -> AsyncIterator[str]:
    base_url = make_url(TEST_DATABASE_URL)
    database_name = f"santa_migr_{uuid4().hex[:12]}"
    admin_url = base_url.set(database="postgres")
    admin_engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    async with admin_engine.connect() as connection:
        await connection.execute(text(f'CREATE DATABASE "{database_name}"'))
    try:
        yield base_url.set(database=database_name).render_as_string(hide_password=False)
    finally:
        async with admin_engine.connect() as connection:
            await connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :name AND pid <> pg_backend_pid()"
                ),
                {"name": database_name},
            )
            await connection.execute(text(f'DROP DATABASE IF EXISTS "{database_name}"'))
        await admin_engine.dispose()


@pytest.mark.asyncio
async def test_migrations_upgrade_downgrade_upgrade_and_no_drift(temporary_database_url: str) -> None:
    await asyncio.to_thread(run_alembic, temporary_database_url, "upgrade", "head")
    await asyncio.to_thread(run_alembic, temporary_database_url, "check")
    await asyncio.to_thread(run_alembic, temporary_database_url, "downgrade", "base")
    engine = create_async_engine(temporary_database_url)
    async with engine.connect() as connection:
        tables = (
            await connection.execute(
                text("SELECT count(*) FROM pg_tables WHERE schemaname = 'public' AND tablename = 'users'")
            )
        ).scalar_one()
    await engine.dispose()
    assert tables == 0
    await asyncio.to_thread(run_alembic, temporary_database_url, "upgrade", "head")
    await asyncio.to_thread(run_alembic, temporary_database_url, "check")


@pytest.mark.asyncio
async def test_migration_rejects_orphan_donations_without_data_loss(temporary_database_url: str) -> None:
    await asyncio.to_thread(run_alembic, temporary_database_url, "upgrade", "2f3b1a9c7d4e")
    engine = create_async_engine(temporary_database_url)
    orphan_payment_id = str(uuid4())
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO users (id, public_id, nickname, avatar_seed, is_admin, is_blocked, "
                "personal_points, personal_level, created_at) "
                "VALUES (1, 'Santa #1', 'Orphan', 'seed', false, false, 0, 1, :now)"
            ),
            {"now": utcnow()},
        )
        await connection.execute(
            text(
                "INSERT INTO donations (user_id, payment_id, amount_minor, message, points, created_at) "
                "VALUES (1, :payment_id, 1000, '', 0, :now)"
            ),
            {"payment_id": orphan_payment_id, "now": utcnow()},
        )
    with pytest.raises(RuntimeError, match="сирот 1"):
        await asyncio.to_thread(run_alembic, temporary_database_url, "upgrade", "head")
    async with engine.connect() as connection:
        donations = (await connection.execute(text("SELECT count(*) FROM donations"))).scalar_one()
        revision = (await connection.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
    assert donations == 1
    assert revision == "2f3b1a9c7d4e"
    async with engine.begin() as connection:
        await connection.execute(text("DELETE FROM donations"))
    await engine.dispose()
    await asyncio.to_thread(run_alembic, temporary_database_url, "upgrade", "head")
    await asyncio.to_thread(run_alembic, temporary_database_url, "check")


@pytest.mark.asyncio
async def test_migration_preserves_existing_rows_and_casts_shares(temporary_database_url: str) -> None:
    await asyncio.to_thread(run_alembic, temporary_database_url, "upgrade", "2f3b1a9c7d4e")
    engine = create_async_engine(temporary_database_url)
    now = utcnow()
    payment_id = str(uuid4())
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO users (id, public_id, nickname, email, avatar_seed, is_admin, is_blocked, "
                "personal_points, personal_level, created_at) "
                "VALUES (1, 'Santa #1', 'Legacy', 'legacy@example.com', 'seed', false, false, 0, 1, :now)"
            ),
            {"now": now},
        )
        await connection.execute(
            text(
                "INSERT INTO payments (id, user_id, amount_minor, message, status, created_at) "
                "VALUES (:payment_id, 1, 1000, '', 'paid', :now)"
            ),
            {"payment_id": payment_id, "now": now},
        )
        await connection.execute(
            text(
                "INSERT INTO donations (user_id, payment_id, amount_minor, message, points, created_at) "
                "VALUES (1, :payment_id, 1000, '', 1.0, :now)"
            ),
            {"payment_id": payment_id, "now": now},
        )
        await connection.execute(
            text(
                "INSERT INTO app_config (id, donations_start, deadline, reveal_at, draw_at, "
                "prize_fund_share, goal_minor, min_donation_minor, updated_at) "
                "VALUES (1, :now, :now, :now, :now, 0.30, 100000, 100, :now)"
            ),
            {"now": now},
        )
        await connection.execute(
            text("INSERT INTO results_snapshots (id, frozen_at, boards) VALUES (1, :now, '{}'::jsonb)"),
            {"now": now},
        )
        await connection.execute(
            text(
                "INSERT INTO draws (id, snapshot_id, total_pool_minor, fund_minor, created_at) "
                "VALUES (1, 1, 1000, 300, :now)"
            ),
            {"now": now},
        )
        await connection.execute(
            text(
                "INSERT INTO payouts (draw_id, user_id, rank, share, amount_minor, status, created_at) "
                "VALUES (1, 1, 1, 0.40, 120, 'mock', :now)"
            ),
            {"now": now},
        )
        await connection.execute(
            text(
                "INSERT INTO audit_log (actor_type, actor_id, action, payload, created_at) "
                "VALUES ('system', 42, 'legacy', '{}'::jsonb, :now)"
            ),
            {"now": now},
        )
    await asyncio.to_thread(run_alembic, temporary_database_url, "upgrade", "head")
    await asyncio.to_thread(run_alembic, temporary_database_url, "check")
    async with engine.connect() as connection:
        share = (await connection.execute(text("SELECT share FROM payouts"))).scalar_one()
        fund_share = (await connection.execute(text("SELECT prize_fund_share FROM app_config"))).scalar_one()
        actor_id = (await connection.execute(text("SELECT actor_id FROM audit_log"))).scalar_one()
        donations = (await connection.execute(text("SELECT count(*) FROM donations"))).scalar_one()
    await engine.dispose()
    assert share == Decimal("0.40000")
    assert fund_share == Decimal("0.30000")
    assert actor_id == 42
    assert donations == 1
