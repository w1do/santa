import json
from typing import Any

import httpx
import pytest
from conftest import build_settings
from cryptography.fernet import Fernet

from santa.core.session_cache import CmsSessionCache
from santa.modules.cms.client import (
    CmsError,
    CmsRateLimitedError,
    CmsUnauthorizedError,
    CmsUnavailableError,
    CmsUser,
    CmsValidationError,
    HttpCmsClient,
    NullCmsClient,
    build_cms_client,
)
from santa.modules.cms.crypto import CmsTokenCipher, build_token_cipher
from santa.modules.cms.fake import FakeCmsClient as RuntimeFakeCmsClient


def make_client(handler: Any, delays: list[float] | None = None, attempts: int = 3) -> HttpCmsClient:
    recorded = delays if delays is not None else []

    async def sleep(delay: float) -> None:
        recorded.append(delay)

    async def wrap(request: httpx.Request) -> httpx.Response:
        result: httpx.Response = handler(request)
        return result

    transport = httpx.MockTransport(wrap)
    http = httpx.AsyncClient(transport=transport)
    return HttpCmsClient(
        "https://cms.example",
        "cms-key",
        timeout=1.0,
        attempts=attempts,
        base_delay=0.2,
        max_delay=1.0,
        client=http,
        sleep=sleep,
    )


def json_response(status: int, payload: Any, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(status, json=payload, headers=headers)


@pytest.mark.asyncio
async def test_http_cms_client_happy_path_and_headers() -> None:
    seen: list[tuple[str, str, dict[str, str], Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        seen.append((request.method, request.url.path, dict(request.headers), body))
        if request.url.path == "/api/v1/auth/register":
            return json_response(
                201,
                {"data": {"token": "tok-1", "user": {"id": 7, "name": "Ann", "email": "a@x.ru", "blocked": False}}},
            )
        if request.url.path == "/api/v1/auth/login":
            return json_response(
                200,
                {"data": {"token": "tok-2", "user": {"id": 7, "name": "Ann", "email": "a@x.ru", "blocked": False}}},
            )
        if request.url.path == "/api/v1/auth/me":
            return json_response(200, {"data": {"id": 7, "name": "Ann", "email": "a@x.ru", "blocked": False}})
        if request.url.path == "/api/v1/auth/logout":
            return httpx.Response(204)
        if request.url.path == "/api/v1/pay/plans":
            return json_response(
                200,
                {
                    "data": [
                        {
                            "code": "month",
                            "name": "Месяц",
                            "price_minor": 5000,
                            "currency": "RUB",
                            "interval": "month",
                            "archived": False,
                        }
                    ]
                },
            )
        if request.url.path == "/api/v1/pay/subscriptions" and request.method == "GET":
            return json_response(
                200,
                {
                    "data": [
                        {
                            "id": "sub-1",
                            "status": "active",
                            "grants_access": True,
                            "current_period_ends_at": "2027-01-01T00:00:00+00:00",
                            "subject": {
                                "code": "month",
                                "name": "Месяц",
                                "price_minor": 5000,
                                "currency": "RUB",
                                "interval": "month",
                            },
                            "payment": {
                                "id": "pay-1",
                                "amount_minor": 5000,
                                "status": "succeeded",
                                "redirect_url": None,
                                "currency": "RUB",
                            },
                        }
                    ]
                },
            )
        if request.url.path == "/api/v1/pay/subscriptions" and request.method == "POST":
            return json_response(
                201,
                {
                    "data": {
                        "subscription": {
                            "id": "sub-2",
                            "status": "pending",
                            "grants_access": False,
                            "subject": {
                                "code": "month",
                                "name": "Месяц",
                                "price_minor": 5000,
                                "currency": "RUB",
                                "interval": "month",
                            },
                            "payment": None,
                        },
                        "payment": {
                            "id": "pay-2",
                            "amount_minor": 5000,
                            "status": "pending",
                            "redirect_url": "https://pay/2",
                            "currency": "RUB",
                        },
                    }
                },
            )
        if request.url.path == "/api/v1/pay/subscriptions/sub-2/cancel":
            return json_response(
                200,
                {
                    "data": {
                        "id": "sub-2",
                        "status": "canceled",
                        "grants_access": True,
                        "subject": {"code": "month", "price_minor": 5000, "interval": "month"},
                        "payment": None,
                    }
                },
            )
        raise AssertionError(request.url.path)

    client = make_client(handler)
    registered = await client.register("a@x.ru", "password1", "Ann")
    assert registered.token == "tok-1"
    assert registered.user.id == "7"
    logged = await client.login("a@x.ru", "password1")
    assert logged.token == "tok-2"
    me = await client.me("tok-2")
    assert me.email == "a@x.ru" and me.blocked is False
    await client.logout("tok-2")
    plans = await client.list_plans()
    assert plans[0].code == "month" and plans[0].price_minor == 5000 and plans[0].interval == "month"
    subscriptions = await client.list_subscriptions("tok-2")
    assert subscriptions[0].id == "sub-1"
    assert subscriptions[0].payment is not None and subscriptions[0].payment.status == "succeeded"
    created = await client.create_subscription("tok-2", "month", "https://site/return", "idem-1")
    assert created.subscription.id == "sub-2"
    assert created.payment is not None and created.payment.redirect_url == "https://pay/2"
    canceled = await client.cancel_subscription("tok-2", "sub-2", "cancel-1")
    assert canceled.status == "canceled"
    assert all(headers.get("x-api-key") == "cms-key" for _, _, headers, _ in seen)
    me_call = next(item for item in seen if item[1] == "/api/v1/auth/me")
    assert me_call[2].get("authorization") == "Bearer tok-2"
    create_call = next(item for item in seen if item[0] == "POST" and item[1] == "/api/v1/pay/subscriptions")
    assert create_call[2].get("idempotency-key") == "idem-1"
    assert create_call[3] == {"plan_code": "month", "return_url": "https://site/return"}
    register_call = next(item for item in seen if item[1] == "/api/v1/auth/register")
    assert register_call[3] == {"email": "a@x.ru", "password": "password1", "name": "Ann"}


@pytest.mark.asyncio
async def test_http_cms_client_maps_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/me"):
            return json_response(401, {"error": {"code": "unauthenticated", "message": "bad token", "details": []}})
        if request.url.path.endswith("/login"):
            return json_response(
                422,
                {"error": {"code": "validation_failed", "message": "invalid", "details": {"password": ["wrong"]}}},
            )
        if request.url.path.endswith("/logout"):
            return json_response(403, {"error": {"code": "forbidden", "message": "nope", "details": None}})
        if request.url.path.endswith("/plans"):
            return json_response(200, {"data": "not-a-list"})
        return json_response(200, {"unexpected": True})

    client = make_client(handler)
    with pytest.raises(CmsUnauthorizedError):
        await client.me("bad")
    with pytest.raises(CmsValidationError) as invalid:
        await client.login("a@x.ru", "bad")
    assert invalid.value.details == {"password": ["wrong"]}
    with pytest.raises(CmsError) as forbidden:
        await client.logout("bad")
    assert forbidden.value.status_code == 403
    with pytest.raises(CmsError) as invalid_list:
        await client.list_plans()
    assert invalid_list.value.code == "cms_invalid_response"


@pytest.mark.asyncio
async def test_http_cms_client_retries_429_with_jitter_and_limit() -> None:
    calls: list[int] = []
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return json_response(
            429,
            {"error": {"code": "too_many_attempts", "message": "Too many attempts.", "details": []}},
        )

    client = make_client(handler, delays, attempts=3)
    with pytest.raises(CmsRateLimitedError) as limited:
        await client.login("a@x.ru", "password1")
    assert limited.value.status_code == 429
    assert len(calls) == 3
    assert len(delays) == 2
    assert all(delay > 0 for delay in delays)
    assert all(delay <= 1.0 for delay in delays)


@pytest.mark.asyncio
async def test_http_cms_client_respects_retry_after() -> None:
    delays: list[float] = []
    responses = [
        json_response(429, {"error": {"code": "rate", "message": "wait", "details": []}}, {"Retry-After": "0.5"}),
        json_response(200, {"data": {"id": 1, "name": "A", "email": "a@x.ru", "blocked": False}}),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return responses.pop(0)

    client = make_client(handler, delays, attempts=2)
    user = await client.me("token")
    assert user.id == "1"
    assert delays and delays[0] <= 1.0


@pytest.mark.asyncio
async def test_http_cms_client_retries_5xx_and_network_errors() -> None:
    calls: list[int] = []
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return json_response(500, {"error": {"code": "internal", "message": "boom", "details": None}})
        return json_response(200, {"data": []})

    client = make_client(handler, delays, attempts=2)
    assert await client.list_plans() == []
    assert len(calls) == 2 and len(delays) == 1

    def network_error(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    broken = make_client(network_error, [], attempts=2)
    with pytest.raises(CmsUnavailableError):
        await broken.list_plans()

    bad_json = make_client(lambda request: httpx.Response(200, text="not json"), [], attempts=1)
    with pytest.raises(CmsError) as invalid:
        await bad_json.list_plans()
    assert invalid.value.code == "cms_invalid_response"


@pytest.mark.asyncio
async def test_http_cms_client_invalid_user_payloads() -> None:
    client = make_client(lambda request: json_response(200, {"data": {"user": {}}}), attempts=1)
    with pytest.raises(CmsError) as register_error:
        await client.register("a@x.ru", "password1")
    assert register_error.value.code == "cms_invalid_response"
    client = make_client(lambda request: json_response(200, {"data": {"token": "t"}}), attempts=1)
    with pytest.raises(CmsError) as login_error:
        await client.login("a@x.ru", "password1")
    assert login_error.value.code == "cms_invalid_response"
    client = make_client(lambda request: json_response(201, {"data": {"payment": {}}}), attempts=1)
    with pytest.raises(CmsError):
        await client.create_subscription("token", "plan", None, "key")


def test_token_cipher_encrypts_and_decrypts() -> None:
    cipher = CmsTokenCipher("any-secret-value")
    encrypted = cipher.encrypt("visitor-token")
    assert encrypted != "visitor-token"
    assert cipher.decrypt(encrypted) == "visitor-token"
    with pytest.raises(ValueError):
        cipher.decrypt("broken")
    with pytest.raises(ValueError):
        CmsTokenCipher("")
    fernet_key = Fernet.generate_key().decode()
    direct = CmsTokenCipher(fernet_key)
    assert direct.decrypt(direct.encrypt("x")) == "x"
    settings = build_settings()
    settings.cms_token_key = None
    derived = build_token_cipher(settings)
    assert derived.decrypt(derived.encrypt("token")) == "token"


def test_build_cms_client_selects_null_without_configuration() -> None:
    settings = build_settings()
    settings.cms_api = None
    settings.cms_api_key = None
    assert isinstance(build_cms_client(settings), NullCmsClient)
    settings.cms_api = "https://cms.example"
    from pydantic import SecretStr

    settings.cms_api_key = SecretStr("key")
    client = build_cms_client(settings)
    assert isinstance(client, HttpCmsClient)


def test_build_cms_client_selects_fake_in_dev() -> None:
    settings = build_settings()
    settings.cms_fake = True
    assert isinstance(build_cms_client(settings), RuntimeFakeCmsClient)


@pytest.mark.asyncio
async def test_fake_cms_plans_and_payment_confirmation() -> None:
    cms = RuntimeFakeCmsClient()
    plans = await cms.list_plans()
    assert sorted(plan.price_minor for plan in plans) == [10_000, 50_000, 100_000]
    auth = await cms.register("fake@example.com", "password123", "Fake")
    created = await cms.create_subscription(
        auth.token, "plan-50000", "http://localhost:3300/donate/return?payment=1", "k"
    )
    assert created.payment is not None
    assert created.payment.status == "pending"
    assert created.payment.redirect_url == f"/api/v1/cms/fake/pay/{created.payment.id}"
    assert created.subscription.status == "pending"
    assert cms.confirm_payment(created.payment.id) == "http://localhost:3300/donate/return?payment=1"
    subscriptions = await cms.list_subscriptions(auth.token)
    assert subscriptions[0].status == "active"
    assert subscriptions[0].grants_access is True
    assert subscriptions[0].payment is not None and subscriptions[0].payment.status == "succeeded"


def test_cms_session_cache_ttl_and_discard() -> None:
    now = [100.0]
    cache = CmsSessionCache(30.0, clock=lambda: now[0])
    user = CmsUser(id="1", name="Ann", email="ann@example.com")
    cache.set("hash", user)
    assert cache.get("hash") == user
    now[0] = 131.0
    assert cache.get("hash") is None
    cache.set("hash", user)
    cache.discard("hash")
    assert cache.get("hash") is None
    disabled = CmsSessionCache(0.0)
    disabled.set("hash", user)
    assert disabled.get("hash") is None
