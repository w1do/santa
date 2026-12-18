import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from support import PAYMENT_WEBHOOK_SECRET, SENT_CODES

from alembic import command
from santa.core.db import Base
from santa.main import create_app
from santa.modules.accounts.sender import LogContactSender
from santa.settings import Settings

TEST_DATABASE_URL = os.getenv(
    "SANTA_TEST_DATABASE_URL",
    "postgresql+asyncpg://santa:santa@localhost:5440/santa_test",
)
MCP_TOKEN = "test-mcp-token-0123456789"


def build_settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url=TEST_DATABASE_URL,
        mcp_token=MCP_TOKEN,
        env="dev",
        payment_webhook_secret=PAYMENT_WEBHOOK_SECRET,
        admin_contacts=["boss@example.com"],
        cors_origins=["http://localhost:3300"],
        rate_limit_auth_per_minute=10000,
        rate_limit_donations_per_hour=10000,
        otp_resend_seconds=0,
        background_enabled=False,
        log_level="WARNING",
    )


BACKEND_ROOT = Path(__file__).resolve().parents[1]


def alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def run_alembic(database_url: str, action: str, revision: str = "head") -> None:
    config = alembic_config(database_url)
    if action == "upgrade":
        command.upgrade(config, revision)
    elif action == "downgrade":
        command.downgrade(config, revision)
    else:
        command.check(config)


async def reset_schema(settings: Settings) -> None:
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
    await engine.dispose()
    await asyncio.to_thread(run_alembic, settings.database_url, "upgrade")


@pytest.fixture(autouse=True)
def isolate_santa_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.startswith("SANTA_"):
            monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def capture_contact_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    SENT_CODES.clear()
    original_send = LogContactSender.send

    async def fake_send(self: LogContactSender, contact: str, code: str) -> None:
        SENT_CODES.setdefault(contact, []).append(code)
        await original_send(self, contact, code)

    monkeypatch.setattr(LogContactSender, "send", fake_send)


@pytest.fixture
def settings() -> Settings:
    return build_settings()


@pytest_asyncio.fixture
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    await reset_schema(settings)
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        yield application


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
