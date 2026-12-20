import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from santa.core.app import AppContext
from santa.core.db import create_engine, create_session_factory
from santa.core.errors import error_payload, register_error_handlers
from santa.core.hub import RealtimeHub
from santa.core.logs import configure_logging
from santa.core.middleware import (
    BodyLimitMiddleware,
    McpAuthMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)
from santa.core.module import load_modules
from santa.core.ratelimit import create_rate_limiter
from santa.core.session_cache import CmsSessionCache
from santa.mcp_server import build_mcp_server
from santa.modules.cms.client import build_cms_client
from santa.modules.cms.crypto import build_token_cipher
from santa.modules.cms.fake import FakeCmsClient, build_fake_pay_router
from santa.settings import Settings

logger = structlog.get_logger("santa.main")

READY_DATABASE_TIMEOUT_SECONDS = 2.0
READY_REDIS_TIMEOUT_SECONDS = 1.0


async def run_background(ctx: AppContext) -> None:
    interval = ctx.settings.background_interval_seconds
    while True:
        for task in ctx.tasks:
            try:
                await task(ctx)
            except Exception:
                logger.exception("Фоновая задача завершилась ошибкой")
        await asyncio.sleep(interval)


def build_context(settings: Settings) -> tuple[AppContext, AsyncEngine]:
    configure_logging(settings.log_level)
    engine = create_engine(settings)
    ctx = AppContext(
        settings=settings,
        session_factory=create_session_factory(engine),
        hub=RealtimeHub(
            max_connections=settings.ws_total_connections,
            max_per_ip=settings.ws_connections_per_ip,
        ),
        rate_limiter=create_rate_limiter(settings),
        cms=build_cms_client(settings),
        token_cipher=build_token_cipher(settings),
        cms_session_cache=CmsSessionCache(settings.cms_session_cache_seconds),
    )
    return ctx, engine


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings if settings is not None else Settings.model_validate({})
    ctx, engine = build_context(resolved)
    specs = load_modules(ctx)
    mcp_server = build_mcp_server(ctx, specs)
    mcp_asgi = mcp_server.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        for hook in ctx.startup_hooks:
            await hook(ctx)
        background_task: asyncio.Task[None] | None = None
        if resolved.background_enabled:
            background_task = asyncio.create_task(run_background(ctx))
        manager_ready = asyncio.Event()
        manager_stop = asyncio.Event()

        async def run_mcp_manager() -> None:
            async with mcp_server.session_manager.run():
                manager_ready.set()
                await manager_stop.wait()

        manager_task = asyncio.create_task(run_mcp_manager())
        await manager_ready.wait()
        try:
            yield
        finally:
            manager_stop.set()
            await asyncio.gather(manager_task, return_exceptions=True)
            if background_task is not None:
                background_task.cancel()
                await asyncio.gather(background_task, return_exceptions=True)
            await ctx.rate_limiter.close()
            await engine.dispose()

    app = FastAPI(
        title="santa",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if resolved.docs_enabled else None,
        redoc_url="/redoc" if resolved.docs_enabled else None,
        openapi_url="/openapi.json" if resolved.docs_enabled else None,
    )
    app.state.ctx = ctx
    app.state.engine = engine
    app.state.mcp = mcp_server
    register_error_handlers(app)
    for spec in specs:
        if spec.router is not None:
            app.include_router(spec.router, prefix="/api/v1")
    if isinstance(ctx.cms, FakeCmsClient):
        app.include_router(build_fake_pay_router(ctx.cms), prefix="/api/v1")

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/health", tags=["health"])
    async def api_health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["health"])
    async def ready() -> JSONResponse:
        checks: dict[str, str] = {}
        try:
            async with asyncio.timeout(READY_DATABASE_TIMEOUT_SECONDS):
                async with engine.connect() as connection:
                    await connection.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception:
            logger.warning("База данных недоступна")
            checks["database"] = "unavailable"
        if resolved.redis_url:
            redis = Redis.from_url(
                resolved.redis_url,
                socket_connect_timeout=READY_REDIS_TIMEOUT_SECONDS,
                socket_timeout=READY_REDIS_TIMEOUT_SECONDS,
            )
            try:
                async with asyncio.timeout(READY_REDIS_TIMEOUT_SECONDS):
                    await redis.ping()
                checks["redis"] = "ok"
            except Exception:
                logger.warning("Redis недоступен")
                checks["redis"] = "unavailable"
            finally:
                with suppress(Exception):
                    await redis.aclose()
        if any(status != "ok" for status in checks.values()):
            return JSONResponse(
                status_code=503,
                content=error_payload("not_ready", "Сервис не готов", {"checks": checks}),
            )
        return JSONResponse(status_code=200, content={"status": "ready"})

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "Idempotency-Key"],
    )
    app.add_middleware(RateLimitMiddleware, settings=resolved, rate_limiter=ctx.rate_limiter)
    app.add_middleware(BodyLimitMiddleware, max_body_bytes=resolved.max_body_bytes)
    app.add_middleware(SecurityHeadersMiddleware, hsts=resolved.hsts, docs_enabled=resolved.docs_enabled)
    app.mount("/", McpAuthMiddleware(mcp_asgi, ctx))
    return app
