from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from support import CONFIG_KEYS, admin_headers, bearer, donate, register, update_config


@pytest.mark.asyncio
async def test_admin_endpoints_require_admin_role(app: FastAPI, client: httpx.AsyncClient) -> None:
    user = await register(client, "Regular", "regular@example.com")
    headers = bearer(user["session_token"])
    anonymous = await client.get("/api/v1/admin/users")
    assert anonymous.status_code == 401
    forbidden = await client.get("/api/v1/admin/users", headers=headers)
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "forbidden"
    for method, path in (
        ("get", "/api/v1/admin/donations"),
        ("get", "/api/v1/admin/config"),
        ("get", "/api/v1/admin/payouts"),
        ("get", "/api/v1/admin/audit"),
        ("post", "/api/v1/admin/results/freeze"),
        ("post", "/api/v1/admin/draw"),
    ):
        response = await getattr(client, method)(path, headers=headers)
        assert response.status_code == 403, path
    admin = await admin_headers(client, app)
    allowed = await client.get("/api/v1/admin/users", headers=admin)
    assert allowed.status_code == 200
    names = [item["nickname"] for item in allowed.json()["items"]]
    assert "Regular" in names and "Boss" in names


@pytest.mark.asyncio
async def test_admin_users_search_and_injection_safety(app: FastAPI, client: httpx.AsyncClient) -> None:
    for index in range(3):
        await register(client, f"SearchUser{index}", f"search{index}@example.com")
    admin = await admin_headers(client, app)
    found = await client.get("/api/v1/admin/users", params={"search": "searchuser1"}, headers=admin)
    assert found.status_code == 200
    assert [item["nickname"] for item in found.json()["items"]] == ["SearchUser1"]
    injection = await client.get(
        "/api/v1/admin/users",
        params={"search": "' OR 1=1 --"},
        headers=admin,
    )
    assert injection.status_code == 200
    assert injection.json()["items"] == []
    wildcard = await client.get("/api/v1/admin/users", params={"search": "%"}, headers=admin)
    assert wildcard.status_code == 200
    assert wildcard.json()["items"] == []
    underscore = await client.get("/api/v1/admin/users", params={"search": "_"}, headers=admin)
    assert underscore.status_code == 200
    assert underscore.json()["items"] == []
    first_page = await client.get("/api/v1/admin/users", params={"limit": 2}, headers=admin)
    assert len(first_page.json()["items"]) == 2
    assert first_page.json()["next_cursor"]
    second_page = await client.get(
        "/api/v1/admin/users",
        params={"limit": 2, "cursor": first_page.json()["next_cursor"]},
        headers=admin,
    )
    assert second_page.status_code == 200
    assert all(
        item["id"] not in {entry["id"] for entry in first_page.json()["items"]} for item in second_page.json()["items"]
    )
    bad_cursor = await client.get("/api/v1/admin/users", params={"cursor": "abc"}, headers=admin)
    assert bad_cursor.status_code == 422


@pytest.mark.asyncio
async def test_admin_block_unblock_and_audit(app: FastAPI, client: httpx.AsyncClient) -> None:
    target = await register(client, "TargetUser", "target@example.com")
    admin = await admin_headers(client, app)
    empty_reason = await client.post(
        f"/api/v1/admin/users/{target['user']['id']}/block",
        json={"reason": ""},
        headers=admin,
    )
    assert empty_reason.status_code == 422
    missing = await client.post(
        "/api/v1/admin/users/999999/block",
        json={"reason": "Нет такого"},
        headers=admin,
    )
    assert missing.status_code == 404
    blocked = await client.post(
        f"/api/v1/admin/users/{target['user']['id']}/block",
        json={"reason": "Спам"},
        headers=admin,
    )
    assert blocked.status_code == 200
    assert blocked.json()["is_blocked"] is True
    assert blocked.json()["block_reason"] == "Спам"
    me = (await client.get("/api/v1/me", headers=bearer(target["session_token"]))).json()
    assert me["is_blocked"] is True
    unblocked = await client.post(
        f"/api/v1/admin/users/{target['user']['id']}/unblock",
        headers=admin,
    )
    assert unblocked.status_code == 200
    assert unblocked.json()["is_blocked"] is False
    audit = await client.get("/api/v1/admin/audit", params={"limit": 50}, headers=admin)
    actions = [item["action"] for item in audit.json()["items"]]
    assert "user_blocked" in actions
    assert "user_unblocked" in actions
    paginated = await client.get("/api/v1/admin/audit", params={"limit": 1}, headers=admin)
    assert len(paginated.json()["items"]) == 1
    assert paginated.json()["next_cursor"]
    second = await client.get(
        "/api/v1/admin/audit",
        params={"limit": 1, "cursor": paginated.json()["next_cursor"]},
        headers=admin,
    )
    assert second.json()["items"][0]["id"] < paginated.json()["items"][0]["id"]


@pytest.mark.asyncio
async def test_admin_config_update_and_validation(app: FastAPI, client: httpx.AsyncClient) -> None:
    admin = await admin_headers(client, app)
    config = await client.get("/api/v1/admin/config", headers=admin)
    assert config.status_code == 200
    defaults = config.json()
    assert defaults["goal_minor"] == 100_000_000
    assert defaults["min_donation_minor"] == 100
    assert defaults["prize_fund_share"] == 0.30
    assert defaults["donations_start"].startswith("2026-12-01T00:00:00")
    assert defaults["deadline"].startswith("2027-01-11T23:59:00")
    assert defaults["reveal_at"].startswith("2027-01-11T23:59:00")
    assert defaults["draw_at"].startswith("2027-01-12T00:00:00")
    now = datetime.now(UTC)
    updated = await update_config(
        client,
        admin,
        donations_start=now - timedelta(hours=1),
        deadline=now + timedelta(hours=1),
        reveal_at=now + timedelta(hours=2),
        draw_at=now + timedelta(hours=3),
        prize_fund_share=0.25,
        goal_minor=50_000_000,
        min_donation_minor=200,
    )
    assert updated["prize_fund_share"] == 0.25
    assert updated["goal_minor"] == 50_000_000
    assert updated["min_donation_minor"] == 200
    stats = (await client.get("/api/v1/stats")).json()
    assert stats["goal_minor"] == 50_000_000
    assert stats["min_donation_minor"] == 200
    assert stats["phase"] == "active"
    payload = {key: updated[key] for key in CONFIG_KEYS}
    invalid_order = dict(payload)
    invalid_order["deadline"] = (now - timedelta(hours=2)).isoformat()
    bad = await client.put("/api/v1/admin/config", json=invalid_order, headers=admin)
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "validation_failed"
    naive = {**payload, "deadline": "2026-12-05T00:00:00", "donations_start": "2026-12-04T00:00:00"}
    naive_response = await client.put("/api/v1/admin/config", json=naive, headers=admin)
    assert naive_response.status_code == 422
    bad_share = {**payload, "prize_fund_share": 1.5}
    assert (await client.put("/api/v1/admin/config", json=bad_share, headers=admin)).status_code == 422
    zero_min = {**payload, "min_donation_minor": 0}
    assert (await client.put("/api/v1/admin/config", json=zero_min, headers=admin)).status_code == 422
    audit = await client.get("/api/v1/admin/audit", params={"limit": 50}, headers=admin)
    assert "config_updated" in [item["action"] for item in audit.json()["items"]]


@pytest.mark.asyncio
async def test_admin_donations_list_and_empty_payouts(app: FastAPI, client: httpx.AsyncClient) -> None:
    donor = await register(client, "ListDonor", "listdonor@example.com")
    await register(client, "ListFriend", "listfriend@example.com")
    await donate(client, donor["session_token"], 5000, "Для админки")
    admin = await admin_headers(client, app)
    donations = await client.get("/api/v1/admin/donations", headers=admin)
    assert donations.status_code == 200
    items = donations.json()["items"]
    assert len(items) == 1
    assert items[0]["amount_minor"] == 5000
    assert items[0]["message"] == "Для админки"
    assert items[0]["user"]["nickname"] == "ListDonor"
    assert items[0]["gift"]["status"] == "assigned"
    assert items[0]["gift"]["recipient_public_id"]
    payouts = await client.get("/api/v1/admin/payouts", headers=admin)
    assert payouts.status_code == 200
    assert payouts.json() == {"items": [], "draw": None}
