import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from santa.settings import Settings

Sleep = Callable[[float], Awaitable[None]]


class CmsError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 502,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


class CmsUnauthorizedError(CmsError):
    def __init__(self, message: str = "CMS отклонила токен посетителя", details: Any = None) -> None:
        super().__init__("cms_unauthorized", message, 401, details)


class CmsRateLimitedError(CmsError):
    def __init__(self, message: str = "CMS ограничила частоту запросов", details: Any = None) -> None:
        super().__init__("cms_rate_limited", message, 429, details)


class CmsValidationError(CmsError):
    def __init__(self, message: str = "CMS отклонила данные запроса", details: Any = None) -> None:
        super().__init__("cms_validation_failed", message, 422, details)


class CmsNotFoundError(CmsError):
    def __init__(self, message: str = "Объект в CMS не найден", details: Any = None) -> None:
        super().__init__("cms_not_found", message, 404, details)


class CmsUnavailableError(CmsError):
    def __init__(self, code: str = "cms_unavailable", message: str = "CMS недоступна") -> None:
        super().__init__(code, message, 503, None)


@dataclass(frozen=True)
class CmsUser:
    id: str
    name: str
    email: str
    blocked: bool = False

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "CmsUser":
        return cls(
            id=str(raw.get("id", "")),
            name=str(raw.get("name") or ""),
            email=str(raw.get("email") or ""),
            blocked=bool(raw.get("blocked", False)),
        )


@dataclass(frozen=True)
class CmsAuthResult:
    token: str
    user: CmsUser


@dataclass(frozen=True)
class CmsPlan:
    code: str
    name: str
    price_minor: int
    currency: str = "RUB"
    interval: str | None = None
    archived: bool = False

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "CmsPlan":
        interval = raw.get("interval")
        return cls(
            code=str(raw.get("code") or ""),
            name=str(raw.get("name") or ""),
            price_minor=int(raw.get("price_minor") or 0),
            currency=str(raw.get("currency") or "RUB"),
            interval=str(interval) if interval is not None else None,
            archived=bool(raw.get("archived", False)),
        )


@dataclass(frozen=True)
class CmsPayment:
    id: str
    amount_minor: int
    status: str
    redirect_url: str | None = None
    currency: str = "RUB"

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "CmsPayment":
        redirect = raw.get("redirect_url")
        return cls(
            id=str(raw.get("id") or ""),
            amount_minor=int(raw.get("amount_minor") or 0),
            status=str(raw.get("status") or ""),
            redirect_url=str(redirect) if redirect is not None else None,
            currency=str(raw.get("currency") or "RUB"),
        )


@dataclass(frozen=True)
class CmsSubscription:
    id: str
    status: str
    grants_access: bool
    plan: CmsPlan
    payment: CmsPayment | None = None
    current_period_ends_at: str | None = None

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "CmsSubscription":
        subject = raw.get("subject")
        plan = CmsPlan.from_dict(subject) if isinstance(subject, dict) else CmsPlan("", "", 0)
        payment_raw = raw.get("payment")
        payment = CmsPayment.from_dict(payment_raw) if isinstance(payment_raw, dict) else None
        ends_at = raw.get("current_period_ends_at")
        return cls(
            id=str(raw.get("id") or ""),
            status=str(raw.get("status") or ""),
            grants_access=bool(raw.get("grants_access", False)),
            plan=plan,
            payment=payment,
            current_period_ends_at=str(ends_at) if ends_at is not None else None,
        )


@dataclass(frozen=True)
class CmsSubscribeResult:
    subscription: CmsSubscription
    payment: CmsPayment | None = None


class CmsClient(Protocol):
    async def register(self, email: str, password: str, name: str | None = None) -> CmsAuthResult: ...

    async def login(self, email: str, password: str) -> CmsAuthResult: ...

    async def me(self, token: str) -> CmsUser: ...

    async def logout(self, token: str) -> None: ...

    async def list_plans(self) -> list[CmsPlan]: ...

    async def list_subscriptions(self, token: str) -> list[CmsSubscription]: ...

    async def create_subscription(
        self,
        token: str,
        plan_code: str,
        return_url: str | None,
        idempotency_key: str,
    ) -> CmsSubscribeResult: ...

    async def cancel_subscription(self, token: str, subscription_id: str, idempotency_key: str) -> CmsSubscription: ...


def _data_object(payload: Any) -> dict[str, Any]:
    if isinstance(payload, dict):
        data = payload.get("data", payload)
        if isinstance(data, dict):
            return data
    raise CmsError("cms_invalid_response", "CMS вернула неожиданный ответ", 502)


def _data_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
    raise CmsError("cms_invalid_response", "CMS вернула неожиданный ответ", 502)


def _error_fields(response: httpx.Response) -> tuple[str, str, Any]:
    try:
        payload = response.json()
    except ValueError:
        return "", response.text[:500], None
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            return (
                str(error.get("code") or ""),
                str(error.get("message") or ""),
                error.get("details"),
            )
    return "", response.text[:500], None


class HttpCmsClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float = 5.0,
        attempts: int = 4,
        base_delay: float = 0.2,
        max_delay: float = 3.0,
        client: httpx.AsyncClient | None = None,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._attempts = max(1, attempts)
        self._base_delay = max(0.0, base_delay)
        self._max_delay = max(0.0, max_delay)
        self._sleep = sleep
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(timeout))

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _backoff(self, attempt: int) -> float:
        raw = self._base_delay * (2**attempt) * random.uniform(0.5, 1.5)
        return min(raw, self._max_delay) if self._max_delay > 0 else raw

    async def _request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        json: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        allow_statuses: tuple[int, ...] = (200, 201, 204),
    ) -> Any:
        headers: dict[str, str] = {"X-Api-Key": self._api_key}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key
        url = f"{self._base_url}{path}"
        response: httpx.Response | None = None
        for attempt in range(self._attempts):
            try:
                response = await self._client.request(method, url, headers=headers, json=json)
            except httpx.HTTPError as error:
                if attempt + 1 < self._attempts:
                    await self._sleep(self._backoff(attempt))
                    continue
                raise CmsUnavailableError("cms_unavailable", "CMS недоступна") from error
            status = response.status_code
            if status == 429:
                if attempt + 1 < self._attempts:
                    retry_after = _parse_retry_after(response)
                    delay = retry_after if retry_after is not None else self._backoff(attempt)
                    if self._max_delay > 0:
                        delay = min(delay, self._max_delay)
                    await self._sleep(delay)
                    continue
                _, message, details = _error_fields(response)
                raise CmsRateLimitedError(message or "CMS ограничила частоту запросов", details)
            if status >= 500:
                if attempt + 1 < self._attempts:
                    await self._sleep(self._backoff(attempt))
                    continue
                _, message, _ = _error_fields(response)
                raise CmsUnavailableError("cms_unavailable", message or "CMS недоступна")
            break
        if response is None:
            raise CmsUnavailableError()
        return self._handle_response(response, allow_statuses)

    def _handle_response(self, response: httpx.Response, allow_statuses: tuple[int, ...]) -> Any:
        status = response.status_code
        if status in allow_statuses:
            if status == 204:
                return None
            try:
                return response.json()
            except ValueError as error:
                raise CmsError("cms_invalid_response", "CMS вернула не JSON", 502) from error
        code, message, details = _error_fields(response)
        if status == 401:
            raise CmsUnauthorizedError(message or "CMS отклонила токен посетителя", details)
        if status == 422:
            raise CmsValidationError(message or "CMS отклонила данные запроса", details)
        if status == 404:
            raise CmsNotFoundError(message or "Объект в CMS не найден", details)
        if status == 429:
            raise CmsRateLimitedError(message or "CMS ограничила частоту запросов", details)
        raise CmsError(code or "cms_error", message or "Ошибка CMS", status, details)

    async def register(self, email: str, password: str, name: str | None = None) -> CmsAuthResult:
        payload: dict[str, Any] = {"email": email, "password": password}
        if name:
            payload["name"] = name
        response = await self._request("POST", "/api/v1/auth/register", json=payload, allow_statuses=(200, 201))
        data = _data_object(response)
        token = str(data.get("token") or "")
        user_raw = data.get("user")
        if not token or not isinstance(user_raw, dict):
            raise CmsError("cms_invalid_response", "CMS не вернула токен пользователя", 502)
        return CmsAuthResult(token=token, user=CmsUser.from_dict(user_raw))

    async def login(self, email: str, password: str) -> CmsAuthResult:
        data = _data_object(
            await self._request("POST", "/api/v1/auth/login", json={"email": email, "password": password})
        )
        token = str(data.get("token") or "")
        user_raw = data.get("user")
        if not token or not isinstance(user_raw, dict):
            raise CmsError("cms_invalid_response", "CMS не вернула токен пользователя", 502)
        return CmsAuthResult(token=token, user=CmsUser.from_dict(user_raw))

    async def me(self, token: str) -> CmsUser:
        data = _data_object(await self._request("GET", "/api/v1/auth/me", token=token))
        return CmsUser.from_dict(data)

    async def logout(self, token: str) -> None:
        await self._request("POST", "/api/v1/auth/logout", token=token, allow_statuses=(200, 204))

    async def list_plans(self) -> list[CmsPlan]:
        payload = await self._request("GET", "/api/v1/pay/plans")
        return [CmsPlan.from_dict(item) for item in _data_list(payload)]

    async def list_subscriptions(self, token: str) -> list[CmsSubscription]:
        payload = await self._request("GET", "/api/v1/pay/subscriptions", token=token)
        return [CmsSubscription.from_dict(item) for item in _data_list(payload)]

    async def create_subscription(
        self,
        token: str,
        plan_code: str,
        return_url: str | None,
        idempotency_key: str,
    ) -> CmsSubscribeResult:
        payload = await self._request(
            "POST",
            "/api/v1/pay/subscriptions",
            token=token,
            json={"plan_code": plan_code, "return_url": return_url},
            idempotency_key=idempotency_key,
            allow_statuses=(200, 201),
        )
        data = _data_object(payload)
        subscription_raw = data.get("subscription")
        if not isinstance(subscription_raw, dict):
            raise CmsError("cms_invalid_response", "CMS не вернула подписку", 502)
        payment_raw = data.get("payment")
        payment = CmsPayment.from_dict(payment_raw) if isinstance(payment_raw, dict) else None
        return CmsSubscribeResult(subscription=CmsSubscription.from_dict(subscription_raw), payment=payment)

    async def cancel_subscription(self, token: str, subscription_id: str, idempotency_key: str) -> CmsSubscription:
        payload = await self._request(
            "POST",
            f"/api/v1/pay/subscriptions/{subscription_id}/cancel",
            token=token,
            idempotency_key=idempotency_key,
        )
        return CmsSubscription.from_dict(_data_object(payload))


class NullCmsClient:
    def _fail(self) -> CmsUnavailableError:
        return CmsUnavailableError("cms_not_configured", "CMS не настроена")

    async def register(self, email: str, password: str, name: str | None = None) -> CmsAuthResult:
        raise self._fail()

    async def login(self, email: str, password: str) -> CmsAuthResult:
        raise self._fail()

    async def me(self, token: str) -> CmsUser:
        raise self._fail()

    async def logout(self, token: str) -> None:
        raise self._fail()

    async def list_plans(self) -> list[CmsPlan]:
        raise self._fail()

    async def list_subscriptions(self, token: str) -> list[CmsSubscription]:
        raise self._fail()

    async def create_subscription(
        self,
        token: str,
        plan_code: str,
        return_url: str | None,
        idempotency_key: str,
    ) -> CmsSubscribeResult:
        raise self._fail()

    async def cancel_subscription(self, token: str, subscription_id: str, idempotency_key: str) -> CmsSubscription:
        raise self._fail()


def build_cms_client(settings: Settings) -> CmsClient:
    if settings.cms_fake:
        if settings.env == "prod":
            raise ValueError("SANTA_CMS_FAKE запрещён в prod")
        from santa.modules.cms.fake import FakeCmsClient

        return FakeCmsClient()
    if settings.cms_api and settings.cms_api_key is not None and settings.cms_api_key.get_secret_value():
        return HttpCmsClient(
            settings.cms_api,
            settings.cms_api_key.get_secret_value(),
            timeout=settings.cms_timeout_seconds,
            attempts=settings.cms_retry_attempts,
            base_delay=settings.cms_retry_base_seconds,
            max_delay=settings.cms_retry_max_seconds,
        )
    return NullCmsClient()


def _parse_retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("Retry-After")
    if raw is None:
        return None
    try:
        value = float(raw.strip())
    except ValueError:
        return None
    return value if value >= 0 else None


@dataclass(frozen=True)
class CmsSettingsSnapshot:
    base_url: str
    project_id: str | None
    timeout: float
    attempts: int
    base_delay: float
    max_delay: float
    extra: dict[str, Any] = field(default_factory=dict)
