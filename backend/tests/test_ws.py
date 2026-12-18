import asyncio
from typing import Any

import pytest
from conftest import build_settings, reset_schema
from fastapi.testclient import TestClient
from support import SENT_CODES, webhook_body, webhook_headers

from santa.main import create_app


def register_and_token(client: TestClient, nickname: str, email: str) -> str:
    registered = client.post(
        "/api/v1/auth/register",
        json={"nickname": nickname, "email": email},
    )
    assert registered.status_code == 202
    verified = client.post(
        "/api/v1/auth/verify",
        json={"contact": email, "code": SENT_CODES[email][-1]},
    )
    assert verified.status_code == 200
    token = verified.cookies.get("santa_session")
    assert token
    client.cookies.clear()
    return token


def run_ws_scenario() -> None:
    settings = build_settings()
    app = create_app(settings)
    with TestClient(app) as client:
        first_token = register_and_token(client, "WsSanta", "ws1@example.com")
        register_and_token(client, "WsFriend", "ws2@example.com")
        headers = {"Authorization": f"Bearer {first_token}"}
        with client.websocket_connect("/api/v1/ws", headers={"Origin": "http://localhost:3300"}) as websocket:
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
                body = webhook_body(created.json()["payment_id"])
                confirmed = client.post(
                    "/api/v1/payments/webhook",
                    content=body,
                    headers=webhook_headers(body),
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
