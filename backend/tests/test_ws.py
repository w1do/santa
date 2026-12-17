import asyncio
from typing import Any

import pytest
from conftest import build_settings, reset_schema
from fastapi.testclient import TestClient

from santa.main import create_app


def run_ws_scenario() -> None:
    settings = build_settings()
    app = create_app(settings)
    with TestClient(app) as client:
        first = client.post(
            "/api/v1/auth/register",
            json={"nickname": "WsSanta", "email": "ws1@example.com"},
        )
        assert first.status_code == 201
        second = client.post(
            "/api/v1/auth/register",
            json={"nickname": "WsFriend", "email": "ws2@example.com"},
        )
        assert second.status_code == 201
        headers = {"Authorization": f"Bearer {first.json()['session_token']}"}
        with client.websocket_connect("/api/v1/ws") as websocket:
            hello: dict[str, Any] = websocket.receive_json()
            assert hello == {"type": "hello", "online": 1}
            websocket.send_json({"type": "ping"})
            pong: dict[str, Any] = websocket.receive_json()
            while pong.get("type") != "pong":
                pong = websocket.receive_json()
            assert pong == {"type": "pong"}
            donations = [
                (5_000_000_000_000_000_000, "Большой раз"),
                (5_000_000_000_000_000_000, "Большой два"),
                (1000, "Маленький"),
            ]
            for amount, message in donations:
                created = client.post(
                    "/api/v1/donations",
                    json={"amount_minor": amount, "message": message},
                    headers=headers,
                )
                assert created.status_code == 201
                confirmed = client.post(
                    f"/api/v1/payments/{created.json()['payment_id']}/confirm",
                    headers=headers,
                )
                assert confirmed.status_code == 200
            messages = [websocket.receive_json() for _ in range(16)]
        kinds = [message["type"] for message in messages]
        assert kinds.count("stats") == 3
        assert kinds.count("feed") == 3
        assert kinds.count("leaderboard") == 9
        assert kinds.count("atmosphere_level") == 1
        level_message = next(message for message in messages if message["type"] == "atmosphere_level")
        assert level_message == {"type": "atmosphere_level", "level": 2, "name": "Хлопушка", "global_bonus": 0.05}
        boards = [message for message in messages if message["type"] == "leaderboard" and message["items"]]
        assert boards
        assert all(message["board"] in {"amount", "count", "santa_index"} for message in boards)
        assert boards[-1]["items"][0]["user"]["nickname"] == "WsSanta"
        feed_message = next(message for message in messages if message["type"] == "feed")
        assert feed_message["item"]["donor"]["nickname"] == "WsSanta"
        stats_message = next(message for message in messages if message["type"] == "stats")
        assert stats_message["data"]["gifts_count"] >= 1


@pytest.mark.asyncio
async def test_websocket_hello_ping_and_domain_events(settings: Any) -> None:
    await reset_schema(settings)
    await asyncio.to_thread(run_ws_scenario)
