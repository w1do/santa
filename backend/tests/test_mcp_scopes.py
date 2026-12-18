import asyncio
import json
import socket
from typing import Any

import httpx
import pytest
import uvicorn
from conftest import build_settings, reset_schema
from fastapi import FastAPI
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult
from pydantic import SecretStr
from sqlalchemy import func, select

from santa.core.scopes import normalize_scopes, parse_token_entries
from santa.main import create_app
from santa.models import AuditLog, Draw
from santa.settings import Settings

READ_TOKEN = "read-token-0123456789"
ADMIN_TOKEN = "admin-token-0123456789"
OLD_TOKEN = "old-token-0123456789012"
NEW_TOKEN = "new-token-0123456789012"


def tool_json(result: CallToolResult) -> Any:
    for block in result.content:
        text = getattr(block, "text", None)
        if isinstance(text, str):
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                continue
    if result.structuredContent is not None:
        return result.structuredContent
    raise AssertionError("В ответе инструмента нет JSON")


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


async def start_server(app: FastAPI) -> tuple[uvicorn.Server, asyncio.Task[None], int]:
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, lifespan="off", log_level="warning"))
    task = asyncio.create_task(server.serve())
    for _ in range(100):
        if server.started:
            break
        await asyncio.sleep(0.05)
    return server, task, port


def initialize_payload() -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1.0"},
        },
    }


def initialize_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }


def test_settings_accept_scoped_tokens_without_legacy_token() -> None:
    settings = Settings(_env_file=None, env="dev", mcp_token=None, mcp_tokens=[f"{READ_TOKEN}:read"])
    credentials = settings.mcp_credentials()
    assert credentials == [(READ_TOKEN, normalize_scopes(["content.read"]))]


def test_token_scopes_are_parsed_and_aliased() -> None:
    tokens = parse_token_entries([f"{READ_TOKEN}:read", f"{ADMIN_TOKEN}:admin;{OLD_TOKEN}:write,auth"])
    assert tokens[READ_TOKEN] == normalize_scopes(["content.read"])
    assert "admin" in tokens[ADMIN_TOKEN]
    assert tokens[OLD_TOKEN] == normalize_scopes(["content.write", "auth"])


@pytest.mark.asyncio
async def test_mcp_scopes_hide_and_forbid_tools() -> None:
    settings = build_settings()
    settings.mcp_token = None
    settings.mcp_tokens = [f"{READ_TOKEN}:content.read", f"{ADMIN_TOKEN}:admin"]
    await reset_schema(settings)
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        server, task, port = await start_server(application)
        try:
            url = f"http://127.0.0.1:{port}/mcp"
            async with httpx.AsyncClient(headers={"Authorization": f"Bearer {READ_TOKEN}"}) as mcp_http:
                transport = streamable_http_client(url, http_client=mcp_http)
                async with transport as (read, write, _):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        names = {tool.name for tool in (await session.list_tools()).tools}
                        assert {"capabilities", "stats_show", "feed_list", "leaderboard_show"} <= names
                        assert "admin_draw" not in names
                        assert "auth_register" not in names
                        capabilities = tool_json(await session.call_tool("capabilities", {}))
                        assert "admin_draw" not in capabilities["tools"]
                        assert "stats_show" in capabilities["tools"]
                        forbidden = await session.call_tool("admin_draw", {"confirm": True})
                        assert forbidden.isError is True
                        assert "forbidden" in str(forbidden.content)
            async with application.state.ctx.session_factory() as db:
                assert await db.scalar(select(func.count(Draw.id))) == 0
                entry = await db.scalar(select(AuditLog).where(AuditLog.action == "mcp.admin_draw"))
                assert entry is not None
                assert entry.payload["outcome"] == "forbidden"
                assert entry.payload["key_prefix"] == READ_TOKEN[:8]
                assert READ_TOKEN not in json.dumps(entry.payload)
            async with httpx.AsyncClient(headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}) as mcp_http:
                transport = streamable_http_client(url, http_client=mcp_http)
                async with transport as (read, write, _):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        names = {tool.name for tool in (await session.list_tools()).tools}
                        assert "admin_draw" in names
                        assert "auth_register" in names
        finally:
            server.should_exit = True
            await task


@pytest.mark.asyncio
async def test_mcp_token_rotation_accepts_previous_token() -> None:
    settings = build_settings()
    settings.mcp_token = SecretStr(NEW_TOKEN)
    settings.mcp_token_previous = SecretStr(OLD_TOKEN)
    await reset_schema(settings)
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        server, task, port = await start_server(application)
        try:
            url = f"http://127.0.0.1:{port}/mcp"
            async with httpx.AsyncClient() as client:
                old = await client.post(url, json=initialize_payload(), headers=initialize_headers(OLD_TOKEN))
                assert old.status_code != 401
                new = await client.post(url, json=initialize_payload(), headers=initialize_headers(NEW_TOKEN))
                assert new.status_code != 401
            application.state.ctx.settings.mcp_token_previous = None
            async with httpx.AsyncClient() as client:
                old = await client.post(url, json=initialize_payload(), headers=initialize_headers(OLD_TOKEN))
                assert old.status_code == 401
                new = await client.post(url, json=initialize_payload(), headers=initialize_headers(NEW_TOKEN))
                assert new.status_code != 401
        finally:
            server.should_exit = True
            await task


@pytest.mark.asyncio
async def test_mcp_rate_limit_per_token() -> None:
    settings = build_settings()
    settings.rate_limit_mcp_per_minute = 1
    await reset_schema(settings)
    application = create_app(settings)
    async with application.router.lifespan_context(application):
        server, task, port = await start_server(application)
        try:
            url = f"http://127.0.0.1:{port}/mcp"
            token = settings.mcp_token.get_secret_value()
            async with httpx.AsyncClient() as client:
                first = await client.post(url, json=initialize_payload(), headers=initialize_headers(token))
                assert first.status_code != 429
                second = await client.post(url, json=initialize_payload(), headers=initialize_headers(token))
                assert second.status_code == 429
                assert second.json()["error"]["code"] == "rate_limited"
        finally:
            server.should_exit = True
            await task
