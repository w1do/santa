import asyncio
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

API_URL = os.getenv("SANTA_DEMO_API_URL", "http://localhost:8300/api/v1")
PREDICTABLE_ADMIN_CONTACT = "admin@santa.local"


def admin_contact() -> str:
    contact = os.getenv("SANTA_DEMO_ADMIN_CONTACT", "").strip()
    if not contact:
        contacts = [item.strip() for item in os.getenv("SANTA_ADMIN_CONTACTS", "").split(",") if item.strip()]
        contact = contacts[0] if contacts else ""
    if not contact:
        raise RuntimeError("SANTA_DEMO_ADMIN_CONTACT не задан: укажите явный контакт администратора для демо")
    if contact.lower() == PREDICTABLE_ADMIN_CONTACT:
        raise RuntimeError("SANTA_DEMO_ADMIN_CONTACT не может быть admin@santa.local: задайте явный контакт")
    return contact


def contact_payload(contact: str) -> dict[str, str]:
    if "@" in contact:
        return {"email": contact}
    return {"phone": contact}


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
    headers = dict(kwargs.pop("headers", {}) or {})
    if method.upper() in ("POST", "PUT", "PATCH", "DELETE"):
        csrf = client.cookies.get("santa_csrf")
        if csrf:
            headers.setdefault("X-CSRF-Token", csrf)
    response = await client.request(method, url, headers=headers, **kwargs)
    if response.status_code != expected:
        raise RuntimeError(f"{method} {url}: {response.status_code} {response.text}")
    if response.status_code == 204:
        return None
    return response.json()


async def verify_contact(client: httpx.AsyncClient, contact: str) -> Any:
    response = await client.get("/auth/dev/code", params={"contact": contact})
    if response.status_code != 200:
        raise RuntimeError(f"GET /auth/dev/code: {response.status_code} {response.text}")
    code = str(response.json()["code"])
    return await call(client, "POST", "/auth/verify", json={"contact": contact, "code": code})


async def register_and_verify(client: httpx.AsyncClient, nickname: str, contact: str) -> Any:
    payload = {"nickname": nickname, **contact_payload(contact)}
    await call(client, "POST", "/auth/register", expected=202, json=payload)
    return await verify_contact(client, contact)


async def run_demo() -> int:
    contact = admin_contact()
    async with (
        httpx.AsyncClient(base_url=API_URL, timeout=30.0) as admin_client,
        httpx.AsyncClient(base_url=API_URL, timeout=30.0) as donor_client,
        httpx.AsyncClient(base_url=API_URL, timeout=30.0) as friend_client,
    ):
        suffix = secrets.token_hex(3)
        await register_and_verify(admin_client, f"DemoAdmin{suffix}", contact)
        config = await call(admin_client, "GET", "/admin/config")
        now = datetime.now(UTC)
        active_config = config_payload(
            config,
            now - timedelta(hours=1),
            now + timedelta(hours=2),
            now + timedelta(hours=3),
            now + timedelta(hours=4),
        )
        await call(admin_client, "PUT", "/admin/config", json=active_config)
        users = [
            await register_and_verify(donor_client, f"DemoSanta{suffix}1", f"demo{suffix}1@santa.local"),
            await register_and_verify(friend_client, f"DemoSanta{suffix}2", f"demo{suffix}2@santa.local"),
        ]
        stats_before = await call(donor_client, "GET", "/stats")
        created = await call(
            donor_client,
            "POST",
            "/donations",
            expected=201,
            json={"amount_minor": 10_000, "message": "С наступающим!"},
        )
        confirmed = await call(
            donor_client,
            "POST",
            f"/payments/dev/mock-webhook/{created['payment_id']}",
            params={"status": "succeeded"},
        )
        stats_after = await call(donor_client, "GET", "/stats")
        feed = await call(donor_client, "GET", "/feed", params={"limit": 3})
        board = await call(donor_client, "GET", "/leaderboard", params={"board": "amount"})
        points_delta = stats_after["atmosphere"]["points"] - stats_before["atmosphere"]["points"]
        final_config = config_payload(
            config,
            now - timedelta(hours=2),
            now,
            now,
            now,
        )
        await call(admin_client, "PUT", "/admin/config", json=final_config)
        frozen = await call(admin_client, "POST", "/admin/results/freeze")
        drawn = await call(admin_client, "POST", "/admin/draw")
        payouts = await call(admin_client, "GET", "/admin/payouts")
        print(f"Пользователи: {len(users)}, регистрация и вход по коду работают")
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
