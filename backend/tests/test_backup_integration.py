import asyncio
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import TEST_DATABASE_URL, reset_schema
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from santa.backup.service import KEY_TABLES, BackupService
from santa.models import User
from santa.settings import BackupSettings, Settings

pytestmark = pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("pg_dump", "pg_restore", "psql")),
    reason="pg_dump/pg_restore/psql недоступны — интеграционный тест бэкапа пропущен",
)

BACKUP_KEY = "backup-integration-key-0123456789abcdef"


def tool_major(tool: str) -> int:
    result = subprocess.run([tool, "--version"], capture_output=True, text=True, check=False)
    match = re.search(r"(\d+)(?:\.\d+)?", result.stdout)
    assert match is not None, result.stdout
    return int(match.group(1))


async def require_matching_client(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        server_version = int(await connection.scalar(text("SHOW server_version_num")))
    server_major = server_version // 10000
    for tool in ("pg_dump", "pg_restore"):
        client_major = tool_major(tool)
        if client_major != server_major:
            pytest.skip(
                f"версия {tool} {client_major} не совпадает с сервером {server_major} — "
                "интеграционный тест бэкапа пропущен"
            )


async def live_counts(engine: AsyncEngine) -> dict[str, int]:
    counts: dict[str, int] = {}
    async with engine.connect() as connection:
        for table in KEY_TABLES:
            counts[table] = int(await connection.scalar(text(f'SELECT count(*) FROM "{table}"')))
    return counts


async def database_exists(engine: AsyncEngine, name: str) -> bool:
    async with engine.connect() as connection:
        value = await connection.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name})
    return value is not None


async def drop_database(engine: AsyncEngine, name: str) -> None:
    async with engine.connect() as connection:
        connection = await connection.execution_options(isolation_level="AUTOCOMMIT")
        await connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


def backup_settings(tmp_path: Path) -> BackupSettings:
    return BackupSettings(
        enabled=True,
        dir=str(tmp_path / "backups"),
        key=SecretStr(BACKUP_KEY),
        keep_daily=7,
        keep_weekly=4,
        keep_monthly=12,
    )


@pytest.mark.asyncio
async def test_backup_create_verify_restore_roundtrip(tmp_path: Path, settings: Settings) -> None:
    await reset_schema(settings)
    engine = create_async_engine(TEST_DATABASE_URL)
    await require_matching_client(engine)
    try:
        async with AsyncSession(engine) as session:
            session.add(
                User(
                    public_id="Santa #9001",
                    nickname="backup-roundtrip",
                    email="backup@example.com",
                    cms_user_id="cms-backup-1",
                    avatar_seed="seed",
                )
            )
            await session.commit()
        counts_before = await live_counts(engine)
        assert counts_before["users"] >= 1
        settings.backup = backup_settings(tmp_path)
        service = BackupService(settings)
        manifest = await asyncio.to_thread(service.create)
        assert manifest.database == "santa_test"
        assert (tmp_path / "backups" / manifest.data_file).is_file()
        assert (tmp_path / "backups" / manifest.manifest_file).is_file()
        verified = await asyncio.to_thread(service.verify, manifest.name)
        assert verified["ok"] is True
        assert verified["missing_tables"] == []
        assert verified["temporary"] is True
        assert verified["tables"] == counts_before
        assert await database_exists(engine, verified["target_database"]) is False
        async with AsyncSession(engine) as session:
            await session.execute(text("DELETE FROM users WHERE nickname = 'backup-roundtrip'"))
            await session.commit()
        counts_after_delete = await live_counts(engine)
        assert counts_after_delete["users"] == counts_before["users"] - 1
        restored = await asyncio.to_thread(service.restore, manifest.name, None, False)
        assert restored["restored"] is True
        assert restored["temporary"] is True
        assert restored["missing_tables"] == []
        assert restored["tables"] == counts_before
        assert await live_counts(engine) == counts_after_delete
        assert await database_exists(engine, restored["target_database"]) is False
        async with AsyncSession(engine) as session:
            nickname = await session.scalar(text("SELECT nickname FROM users WHERE nickname = 'backup-roundtrip'"))
        assert nickname is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_backup_restore_into_named_database(tmp_path: Path, settings: Settings) -> None:
    await reset_schema(settings)
    engine = create_async_engine(TEST_DATABASE_URL)
    target = "santa_test_backup_target"
    try:
        await require_matching_client(engine)
        async with AsyncSession(engine) as session:
            session.add(
                User(
                    public_id="Santa #9002",
                    nickname="backup-named",
                    email="backup-named@example.com",
                    cms_user_id="cms-backup-2",
                    avatar_seed="seed",
                )
            )
            await session.commit()
        counts_before = await live_counts(engine)
        settings.backup = backup_settings(tmp_path)
        service = BackupService(settings)
        manifest = await asyncio.to_thread(service.create)
        restored = await asyncio.to_thread(service.restore, manifest.name, target, False)
        assert restored["restored"] is True
        assert restored["temporary"] is False
        assert restored["target_database"] == target
        assert restored["missing_tables"] == []
        assert restored["tables"] == counts_before
        assert await database_exists(engine, target) is True
    finally:
        try:
            await drop_database(engine, target)
        finally:
            await engine.dispose()
