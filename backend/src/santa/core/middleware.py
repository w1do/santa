import hashlib
import secrets

from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from santa.api.deps import client_key
from santa.core.app import AppContext
from santa.core.errors import error_payload
from santa.core.mcp import current_scopes, current_token_prefix
from santa.core.ratelimit import RateLimiter
from santa.settings import Settings

API_CSP = "default-src 'none'; frame-ancestors 'none'"
HSTS_VALUE = "max-age=31536000; includeSubDomains"
DOCUMENTATION_PATHS = ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect")


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, *, hsts: bool = False, docs_enabled: bool = False) -> None:
        self.app = app
        self.hsts = hsts
        self.docs_enabled = docs_enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = str(scope.get("path", ""))

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "no-referrer")
                headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
                if not (self.docs_enabled and path in DOCUMENTATION_PATHS):
                    headers.setdefault("Content-Security-Policy", API_CSP)
                if self.hsts:
                    headers.setdefault("Strict-Transport-Security", HSTS_VALUE)
            await send(message)

        await self.app(scope, receive, send_with_headers)


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, *, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        content_length = headers.get("content-length")
        if content_length is not None:
            try:
                declared = int(content_length)
            except ValueError:
                declared = 0
            if declared > self.max_body_bytes:
                await self.reject(scope, receive, send)
                return
        messages: list[Message] = []
        total = 0
        trailing: Message | None = None
        while True:
            message = await receive()
            if message["type"] != "http.request":
                trailing = message
                break
            body = message.get("body", b"")
            total += len(body)
            if total > self.max_body_bytes:
                await self.reject(scope, receive, send)
                return
            messages.append(message)
            if not message.get("more_body", False):
                break
        index = 0

        async def replay() -> Message:
            nonlocal index
            if index < len(messages):
                message = messages[index]
                index += 1
                return message
            if trailing is not None:
                return trailing
            return await receive()

        await self.app(scope, replay, send)

    async def reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            status_code=413,
            content=error_payload(
                "payload_too_large",
                "Тело запроса слишком большое",
                {"max_bytes": self.max_body_bytes},
            ),
        )
        await response(scope, receive, send)


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp, *, settings: Settings, rate_limiter: RateLimiter) -> None:
        self.app = app
        self.settings = settings
        self.rate_limiter = rate_limiter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = str(scope.get("path", ""))
        method = str(scope.get("method", "GET")).upper()
        bucket: str | None = None
        limit = 0
        if method == "GET" and path in ("/api/v1/feed", "/api/v1/stats", "/api/v1/leaderboard"):
            bucket = "public"
            limit = self.settings.rate_limit_public_per_minute
        elif method == "POST" and (
            path == "/api/v1/payments/webhook" or path.startswith("/api/v1/payments/dev/mock-webhook/")
        ):
            bucket = "webhook"
            limit = self.settings.rate_limit_webhook_per_minute
        if bucket is not None:
            request = Request(scope)
            address = client_key(request, self.settings.trusted_proxies)
            if not await self.rate_limiter.allow(f"{bucket}:{address}", limit=limit, window_seconds=60.0):
                response = JSONResponse(
                    status_code=429,
                    content=error_payload("rate_limited", "Слишком много запросов", {"window_seconds": 60.0}),
                    headers={"Retry-After": "60"},
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


class McpAuthMiddleware:
    def __init__(self, app: ASGIApp, ctx: AppContext) -> None:
        self.app = app
        self.ctx = ctx

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = str(scope.get("path", ""))
        if path != "/mcp" and not path.startswith("/mcp/"):
            response = JSONResponse(status_code=404, content=error_payload("not_found", "Not Found", None))
            await response(scope, receive, send)
            return
        headers = Headers(scope=scope)
        authorization = headers.get("authorization", "")
        provided = ""
        if authorization.lower().startswith("bearer "):
            provided = authorization[7:].strip()
        elif headers.get("x-api-key"):
            provided = headers.get("x-api-key", "").strip()
        scopes: frozenset[str] | None = None
        if provided:
            for token, token_scopes in self.ctx.settings.mcp_credentials():
                if secrets.compare_digest(provided.encode(), token.encode()):
                    scopes = token_scopes
        if scopes is None:
            response = JSONResponse(
                status_code=401,
                content=error_payload("unauthorized", "Неверный или отсутствующий токен MCP", None),
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return
        token_id = hashlib.sha256(provided.encode()).hexdigest()[:16]
        if not await self.ctx.rate_limiter.allow(
            f"mcp:{token_id}",
            limit=self.ctx.settings.rate_limit_mcp_per_minute,
            window_seconds=60.0,
        ):
            response = JSONResponse(
                status_code=429,
                content=error_payload("rate_limited", "Слишком много запросов", {"window_seconds": 60.0}),
                headers={"Retry-After": "60"},
            )
            await response(scope, receive, send)
            return
        scopes_token = current_scopes.set(scopes)
        prefix_token = current_token_prefix.set(provided[:8])
        try:
            await self.app(scope, receive, send)
        finally:
            current_scopes.reset(scopes_token)
            current_token_prefix.reset(prefix_token)
