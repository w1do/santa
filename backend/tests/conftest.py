import os
from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine

from santa.core.db import Base
from santa.main import create_app
from santa.settings import Settings

TEST_DATABASE_URL = os.getenv(
    "SANTA_TEST_DATABASE_URL",
    "postgresql+asyncpg://santa:santa@localhost:5440/santa_test",
)
MCP_TOKEN = "test-mcp-token-0123456789"


def build_settings() -> Settings:
    return Settings(
        database_url=TEST_DATABASE_URL,
        mcp_token=MCP_TOKEN,
        admin_contacts=["admin@santa.local"],
        cors_origins=["http://localhost:3300"],
        rate_limit_auth_per_minute=10000,
        rate_limit_donations_per_hour=10000,
        background_enabled=False,
        log_level="WARNING",
    )


async def reset_schema(settings: Settings) -> None:
    engine = create_async_engine(settings.database_url)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()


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
