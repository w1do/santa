import asyncio
import json
import socket
from typing import Any

import httpx
import pytest
import uvicorn
from conftest import MCP_TOKEN
from fastapi import FastAPI
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult
from support import latest_code, webhook_body, webhook_headers

EXPECTED_TOOLS = {
    "capabilities",
    "audit_list",
    "auth_register",
    "auth_login",
    "auth_verify",
    "auth_logout",
    "me_show",
    "me_donations",
    "me_gifts_received",
    "donations_create",
    "payments_mock_complete",
    "stats_show",
    "atmosphere_levels",
    "feed_list",
    "gifts_show",
    "leaderboard_show",
    "payouts_list",
    "admin_users_list",
    "admin_user_block",
    "admin_user_unblock",
    "admin_donations_list",
    "admin_config_show",
    "admin_config_update",
    "admin_results_freeze",
    "admin_draw",
    "realtime_status",
}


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


@pytest.mark.asyncio
async def test_mcp_requires_token(app: FastAPI) -> None:
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, lifespan="off", log_level="warning"))
    task = asyncio.create_task(server.serve())
    for _ in range(100):
        if server.started:
            break
        await asyncio.sleep(0.05)
    try:
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1.0"},
            },
        }
        headers = {"Accept": "application/json, text/event-stream"}
        async with httpx.AsyncClient() as client:
            missing = await client.post(f"http://127.0.0.1:{port}/mcp", json=payload, headers=headers)
            assert missing.status_code == 401
            wrong = await client.post(
                f"http://127.0.0.1:{port}/mcp",
                json=payload,
                headers={**headers, "Authorization": "Bearer wrong-token"},
            )
            assert wrong.status_code == 401
            assert wrong.json()["error"]["code"] == "unauthorized"
    finally:
        server.should_exit = True
        await task


@pytest.mark.asyncio
async def test_mcp_tools_call_lifecycle_and_audit(app: FastAPI) -> None:
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, lifespan="off", log_level="warning"))
    task = asyncio.create_task(server.serve())
    for _ in range(100):
        if server.started:
            break
        await asyncio.sleep(0.05)
    try:
        url = f"http://127.0.0.1:{port}/mcp"
        headers = {"Authorization": f"Bearer {MCP_TOKEN}"}
        async with httpx.AsyncClient(headers=headers) as mcp_http:
            transport = streamable_http_client(url, http_client=mcp_http)
            async with transport as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    names = {tool.name for tool in tools.tools}
                    assert EXPECTED_TOOLS <= names
                    capabilities = tool_json(await session.call_tool("capabilities", {}))
                    assert capabilities["project"] == "santa"
                    assert set(capabilities["tools"]) == EXPECTED_TOOLS
                    first = tool_json(
                        await session.call_tool(
                            "auth_register",
                            {"nickname": "McpSanta", "email": "mcp1@example.com"},
                        )
                    )
                    assert first == {"status": "code_sent"}
                    first_verified = tool_json(
                        await session.call_tool(
                            "auth_verify",
                            {"contact": "mcp1@example.com", "code": latest_code("mcp1@example.com")},
                        )
                    )
                    assert first_verified["user"]["public_id"].startswith("Santa #")
                    assert first_verified["session_token"]
                    second = tool_json(
                        await session.call_tool(
                            "auth_register",
                            {"nickname": "McpFriend", "email": "mcp2@example.com"},
                        )
                    )
                    assert second == {"status": "code_sent"}
                    second_verified = tool_json(
                        await session.call_tool(
                            "auth_verify",
                            {"contact": "mcp2@example.com", "code": latest_code("mcp2@example.com")},
                        )
                    )
                    assert second_verified["session_token"]
                    created = tool_json(
                        await session.call_tool(
                            "donations_create",
                            {
                                "contact": "mcp1@example.com",
                                "amount_minor": 10000,
                                "message": "Через MCP",
                            },
                        )
                    )
                    body = webhook_body(created["payment_id"], "succeeded")
                    webhook = await mcp_http.post(
                        f"http://127.0.0.1:{port}/api/v1/payments/webhook",
                        content=body,
                        headers=webhook_headers(body),
                    )
                    assert webhook.status_code == 200, webhook.text
                    confirmed = webhook.json()
                    assert confirmed["gift"]["status"] == "assigned"
                    me = tool_json(await session.call_tool("me_show", {"contact": "mcp1@example.com"}))
                    assert me["nickname"] == "McpSanta"
                    stats = tool_json(await session.call_tool("stats_show", {}))
                    assert stats["collected_minor"] == 10000
                    feed = tool_json(await session.call_tool("feed_list", {"limit": 5}))
                    assert feed["items"][0]["donor"]["nickname"] == "McpSanta"
                    leaderboard = tool_json(
                        await session.call_tool("leaderboard_show", {"board": "amount", "limit": 10})
                    )
                    assert leaderboard["board"] == "amount"
                    config = tool_json(await session.call_tool("admin_config_show", {}))
                    updated = tool_json(
                        await session.call_tool(
                            "admin_config_update",
                            {
                                "donations_start": config["donations_start"],
                                "deadline": config["deadline"],
                                "reveal_at": config["reveal_at"],
                                "draw_at": config["draw_at"],
                                "prize_fund_share": 0.25,
                                "goal_minor": config["goal_minor"],
                                "min_donation_minor": config["min_donation_minor"],
                            },
                        )
                    )
                    assert updated["prize_fund_share"] == 0.25
                    need_confirm = await session.call_tool("admin_results_freeze", {})
                    assert need_confirm.isError is True
                    assert "confirmation_required" in str(need_confirm.content)
                    frozen = tool_json(await session.call_tool("admin_results_freeze", {"confirm": True}))
                    assert frozen["frozen_at"]
                    draw_unconfirmed = await session.call_tool("admin_draw", {})
                    assert draw_unconfirmed.isError is True
                    drawn = tool_json(await session.call_tool("admin_draw", {"confirm": True}))
                    assert drawn["draw_id"] >= 1
                    payouts = tool_json(await session.call_tool("payouts_list", {}))
                    assert payouts["draw"]["id"] == drawn["draw_id"]
                    missing = await session.call_tool("gifts_show", {"gift_id": 999999, "contact": "mcp1@example.com"})
                    assert missing.isError is True
                    assert "not_found" in str(missing.content)
                    audit = tool_json(await session.call_tool("audit_list", {"limit": 100}))
                    actions = [item["action"] for item in audit["items"]]
                    for expected in (
                        "mcp.capabilities",
                        "mcp.auth_register",
                        "mcp.auth_verify",
                        "mcp.donations_create",
                        "mcp.admin_results_freeze",
                        "mcp.admin_draw",
                        "draw_completed",
                        "results_frozen",
                        "config_updated",
                    ):
                        assert expected in actions, expected
                    mcp_entry = next(item for item in audit["items"] if item["action"] == "draw_completed")
                    assert mcp_entry["actor_type"] == "mcp"
                    tool_entry = next(item for item in audit["items"] if item["action"] == "mcp.admin_draw")
                    assert tool_entry["actor_type"] == "mcp"
    finally:
        server.should_exit = True
        await task
