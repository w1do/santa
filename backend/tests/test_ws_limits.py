import asyncio
from typing import Any

import pytest
from conftest import build_settings, reset_schema
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from santa.main import create_app
from santa.settings import Settings

ALLOWED_ORIGIN = {"Origin": "http://localhost:3300"}


def test_ws_limit_aliases_are_supported() -> None:
    settings = Settings(
        _env_file=None,
        mcp_token="test-token-0123456789",
        env="dev",
        ws_max_connections=5,
        ws_max_per_ip=2,
    )
    assert settings.ws_total_connections == 5
    assert settings.ws_connections_per_ip == 2


def make_app(settings: Settings) -> TestClient:
    application = create_app(settings)
    return TestClient(application)


def receive_until_closed(websocket: Any) -> WebSocketDisconnect:
    with pytest.raises(WebSocketDisconnect) as error:
        while True:
            websocket.receive_json()
    return error.value


def run_origin_scenario() -> None:
    settings = build_settings()
    with make_app(settings) as client:
        with pytest.raises(WebSocketDisconnect) as error:
            with client.websocket_connect("/api/v1/ws", headers={"Origin": "http://evil.example"}):
                pass
        assert error.value.code == 1008
        with pytest.raises(WebSocketDisconnect) as missing:
            with client.websocket_connect("/api/v1/ws"):
                pass
        assert missing.value.code == 1008


@pytest.mark.asyncio
async def test_websocket_rejects_foreign_or_missing_origin(settings: Settings) -> None:
    await reset_schema(settings)
    await asyncio.to_thread(run_origin_scenario)


def run_message_size_scenario() -> None:
    settings = build_settings()
    settings.ws_max_message_bytes = 32
    with make_app(settings) as client:
        with client.websocket_connect("/api/v1/ws", headers=ALLOWED_ORIGIN) as websocket:
            websocket.receive_json()
            websocket.send_text("x" * 64)
            error = receive_until_closed(websocket)
        assert error.code == 1009


@pytest.mark.asyncio
async def test_websocket_closes_on_oversized_message(settings: Settings) -> None:
    await reset_schema(settings)
    await asyncio.to_thread(run_message_size_scenario)


def run_connection_limit_scenario() -> None:
    settings = build_settings()
    settings.ws_max_connections_per_ip = 1
    with make_app(settings) as client:
        with client.websocket_connect("/api/v1/ws", headers=ALLOWED_ORIGIN) as first:
            assert first.receive_json()["type"] == "hello"
            with pytest.raises(WebSocketDisconnect) as error:
                with client.websocket_connect("/api/v1/ws", headers=ALLOWED_ORIGIN):
                    pass
            assert error.value.code == 1008
            first.send_json({"type": "ping"})
            message = first.receive_json()
            while message.get("type") != "pong":
                message = first.receive_json()
            assert message == {"type": "pong"}


@pytest.mark.asyncio
async def test_websocket_enforces_connection_limit_per_ip(settings: Settings) -> None:
    await reset_schema(settings)
    await asyncio.to_thread(run_connection_limit_scenario)


def run_message_rate_scenario() -> None:
    settings = build_settings()
    with make_app(settings) as client:
        with client.websocket_connect("/api/v1/ws", headers=ALLOWED_ORIGIN) as websocket:
            websocket.receive_json()
            for _ in range(11):
                websocket.send_json({"type": "ping"})
            error = receive_until_closed(websocket)
        assert error.code == 1008


@pytest.mark.asyncio
async def test_websocket_closes_on_message_flood(settings: Settings) -> None:
    await reset_schema(settings)
    await asyncio.to_thread(run_message_rate_scenario)
