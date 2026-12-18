import httpx
import pytest
from support import bearer, create_donation, register


@pytest.mark.asyncio
async def test_cookie_mutation_requires_matching_csrf_token(client: httpx.AsyncClient) -> None:
    await register(client, "CsrfCookie", "csrf-cookie@example.com", keep_cookies=True)
    csrf = client.cookies.get("santa_csrf")
    assert csrf
    payload = {"amount_minor": 1000, "message": "Проверка CSRF"}
    without_header = await client.post("/api/v1/donations", json=payload)
    assert without_header.status_code == 403
    assert without_header.json()["error"]["code"] == "csrf_failed"
    wrong_header = await client.post("/api/v1/donations", json=payload, headers={"X-CSRF-Token": "wrong-token"})
    assert wrong_header.status_code == 403
    assert wrong_header.json()["error"]["code"] == "csrf_failed"
    with_header = await client.post(
        "/api/v1/donations",
        json=payload,
        headers={"X-CSRF-Token": csrf},
    )
    assert with_header.status_code == 201
    assert with_header.json()["status"] == "pending"


@pytest.mark.asyncio
async def test_bearer_mutations_do_not_require_csrf(client: httpx.AsyncClient) -> None:
    donor = await register(client, "CsrfBearer", "csrf-bearer@example.com")
    client.cookies.clear()
    await register(client, "CsrfReceiver", "csrf-receiver@example.com")
    client.cookies.clear()
    created = await create_donation(client, str(donor["session_token"]), 1000, "Bearer без CSRF")
    assert created["status"] == "pending"
    status = await client.get(
        f"/api/v1/payments/{created['payment_id']}/status",
        headers=bearer(str(donor["session_token"])),
    )
    assert status.status_code == 200
    assert status.json()["status"] == "paid"
