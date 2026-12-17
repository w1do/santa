import re

import httpx
import pytest
from fastapi import FastAPI
from support import bearer, login, register


@pytest.mark.asyncio
async def test_register_returns_public_id_and_session(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "Katyusha", "email": "katya@example.com"},
    )
    assert response.status_code == 201
    body = response.json()
    assert re.match(r"^Santa #\d+$", body["user"]["public_id"])
    assert body["user"]["nickname"] == "Katyusha"
    assert len(body["session_token"]) > 20
    cookies = response.headers.get_list("set-cookie")
    session_cookie = next(cookie for cookie in cookies if cookie.startswith("santa_session="))
    csrf_cookie = next(cookie for cookie in cookies if cookie.startswith("santa_csrf="))
    assert "httponly" in session_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()
    assert "samesite=lax" in session_cookie.lower()


@pytest.mark.asyncio
async def test_register_duplicate_contacts_and_nickname(client: httpx.AsyncClient) -> None:
    await register(client, "DmitryFX", "dmitry@example.com")
    same_email = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "Other", "email": "DMITRY@example.com"},
    )
    assert same_email.status_code == 409
    assert same_email.json()["error"]["code"] == "contact_taken"
    same_nickname = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "dmitryfx", "phone": "+79990001122"},
    )
    assert same_nickname.status_code == 409
    assert same_nickname.json()["error"]["code"] == "nickname_taken"
    same_phone = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "PhoneUser", "phone": "+7 999 000-11-22"},
    )
    assert same_phone.status_code == 201
    duplicate_phone = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "PhoneUser2", "phone": "+79990001122"},
    )
    assert duplicate_phone.status_code == 409
    assert duplicate_phone.json()["error"]["code"] == "contact_taken"


@pytest.mark.asyncio
async def test_register_validation_errors(client: httpx.AsyncClient) -> None:
    without_contact = await client.post("/api/v1/auth/register", json={"nickname": "NoContact"})
    assert without_contact.status_code == 422
    assert without_contact.json()["error"]["code"] == "validation_failed"
    bad_email = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "BadEmail", "email": "not-an-email"},
    )
    assert bad_email.status_code == 422
    bad_phone = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "BadPhone", "phone": "abc"},
    )
    assert bad_phone.status_code == 422


@pytest.mark.asyncio
async def test_login_by_email_and_phone(client: httpx.AsyncClient) -> None:
    registered = await register(client, "AlexGame", "alex@example.com", "+79991234567")
    by_email = await login(client, email="ALEX@example.com")
    assert by_email["user"]["public_id"] == registered["user"]["public_id"]
    by_phone = await login(client, phone="+7 999 123-45-67")
    assert by_phone["user"]["id"] == registered["user"]["id"]
    missing = await client.post("/api/v1/auth/login", json={"email": "nobody@example.com"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


@pytest.mark.asyncio
async def test_me_requires_session_and_returns_profile(client: httpx.AsyncClient) -> None:
    anonymous = await client.get("/api/v1/me")
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "unauthorized"
    registered = await register(client, "DenisAI", "denis@example.com")
    me = await client.get("/api/v1/me", headers=bearer(registered["session_token"]))
    assert me.status_code == 200
    body = me.json()
    assert body["nickname"] == "DenisAI"
    assert body["is_admin"] is False
    assert body["level"]["number"] == 1
    assert body["level"]["personal_mult"] == 1.0
    assert body["points"] == 0.0
    assert body["tickets"] == 0.0
    assert body["totals"] == {"donated_minor": 0, "gifts_sent": 0, "gifts_received": 0}
    assert "chance" in body and "next_level_points" in body


@pytest.mark.asyncio
async def test_logout_revokes_session(client: httpx.AsyncClient) -> None:
    registered = await register(client, "DevMax", "devmax@example.com")
    headers = bearer(registered["session_token"])
    logout = await client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204
    after = await client.get("/api/v1/me", headers=headers)
    assert after.status_code == 401


@pytest.mark.asyncio
async def test_csrf_double_submit_for_cookie_session(client: httpx.AsyncClient) -> None:
    created = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "CookieUser", "email": "cookie@example.com"},
    )
    assert created.status_code == 201
    csrf = client.cookies.get("santa_csrf")
    assert csrf
    without_header = await client.post("/api/v1/auth/logout")
    assert without_header.status_code == 403
    assert without_header.json()["error"]["code"] == "csrf_failed"
    with_header = await client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert with_header.status_code == 204
    after = await client.get("/api/v1/me")
    assert after.status_code == 401


@pytest.mark.asyncio
async def test_cookie_session_allows_reads(app: FastAPI, client: httpx.AsyncClient) -> None:
    created = await client.post(
        "/api/v1/auth/register",
        json={"nickname": "ReadUser", "email": "read@example.com"},
    )
    assert created.status_code == 201
    me = await client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["nickname"] == "ReadUser"
