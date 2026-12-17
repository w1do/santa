import asyncio
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

API_URL = os.getenv("SANTA_DEMO_API_URL", "http://localhost:8300/api/v1")
ADMIN_CONTACT = os.getenv("SANTA_DEMO_ADMIN_CONTACT", "admin@santa.local")


def contact_payload(contact: str) -> dict[str, str]:
    if "@" in contact:
        return {"email": contact}
    return {"phone": contact}


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def config_payload(
    config: dict[str, Any],
    start: datetime,
    deadline: datetime,
    reveal_at: datetime,
    draw_at: datetime,
) -> dict[str, Any]:
    return {
        "donations_start": start.isoformat(),
        "deadline": deadline.isoformat(),
        "reveal_at": reveal_at.isoformat(),
        "draw_at": draw_at.isoformat(),
        "prize_fund_share": config["prize_fund_share"],
        "goal_minor": config["goal_minor"],
        "min_donation_minor": config["min_donation_minor"],
    }


async def call(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    expected: int = 200,
    **kwargs: Any,
) -> Any:
    response = await client.request(method, url, **kwargs)
    if response.status_code != expected:
        raise RuntimeError(f"{method} {url}: {response.status_code} {response.text}")
    if response.status_code == 204:
        return None
    return response.json()


async def run_demo() -> int:
    async with httpx.AsyncClient(base_url=API_URL, timeout=30.0) as client:
        login = await call(client, "POST", "/auth/login", json=contact_payload(ADMIN_CONTACT))
        admin_headers = bearer(login["session_token"])
        config = await call(client, "GET", "/admin/config", headers=admin_headers)
        now = datetime.now(UTC)
        active_config = config_payload(
            config,
            now - timedelta(hours=1),
            now + timedelta(hours=2),
            now + timedelta(hours=3),
            now + timedelta(hours=4),
        )
        await call(client, "PUT", "/admin/config", json=active_config, headers=admin_headers)
        suffix = secrets.token_hex(3)
        users: list[dict[str, Any]] = []
        for index in (1, 2):
            registered = await call(
                client,
                "POST",
                "/auth/register",
                expected=201,
                json={
                    "nickname": f"DemoSanta{suffix}{index}",
                    "email": f"demo{suffix}{index}@santa.local",
                },
            )
            users.append(registered)
        donor = users[0]
        donor_headers = bearer(donor["session_token"])
        stats_before = await call(client, "GET", "/stats")
        created = await call(
            client,
            "POST",
            "/donations",
            expected=201,
            headers=donor_headers,
            json={"amount_minor": 10_000, "message": "С наступающим!"},
        )
        confirmed = await call(
            client,
            "POST",
            f"/payments/{created['payment_id']}/confirm",
            headers=donor_headers,
        )
        stats_after = await call(client, "GET", "/stats")
        feed = await call(client, "GET", "/feed", params={"limit": 3})
        board = await call(client, "GET", "/leaderboard", params={"board": "amount"})
        points_delta = stats_after["atmosphere"]["points"] - stats_before["atmosphere"]["points"]
        final_config = config_payload(
            config,
            now - timedelta(hours=2),
            now,
            now,
            now,
        )
        await call(client, "PUT", "/admin/config", json=final_config, headers=admin_headers)
        frozen = await call(client, "POST", "/admin/results/freeze", headers=admin_headers)
        drawn = await call(client, "POST", "/admin/draw", headers=admin_headers)
        payouts = await call(client, "GET", "/admin/payouts", headers=admin_headers)
        print(f"Пользователи: {len(users)}, регистрация и вход по контакту работают")
        print(
            f"Донат: {created['amount_minor']} копеек, подарок #{confirmed['gift']['id']} "
            f"({confirmed['gift']['status']}), очки +{confirmed['atmosphere']['points_added']:.2f}"
        )
        print(
            f"Атмосфера: +{points_delta:.2f} очков, уровень {stats_after['atmosphere']['level']} "
            f"({stats_after['atmosphere']['level_name']})"
        )
        print(f"Лента: {len(feed['items'])} записей, лидерборд: {len(board['items'])} мест")
        print(f"Фиксация: {frozen['frozen_at']}, розыгрыш #{drawn['draw_id']}")
        print(
            f"Выплаты: {len(payouts['items'])}, фонд {payouts['draw']['fund_minor']} копеек, "
            f"статус {payouts['items'][0]['status'] if payouts['items'] else 'нет'}"
        )
    return 0


def main() -> int:
    try:
        return asyncio.run(run_demo())
    except RuntimeError as error:
        print(f"Демо-сценарий не выполнен: {error}")
        return 1
    except httpx.HTTPError as error:
        print(f"Бэкенд недоступен по {API_URL}: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
