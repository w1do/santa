import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from santa.core.app import AppContext
from santa.core.db import create_engine, create_session_factory
from santa.core.errors import error_payload, register_error_handlers
from santa.core.logs import configure_logging
from santa.core.middleware import McpAuthMiddleware, SecurityHeadersMiddleware
from santa.core.module import load_modules
from santa.mcp_server import build_mcp_server
from santa.settings import Settings

logger = structlog.get_logger("santa.main")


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
    ctx = AppContext(settings=settings, session_factory=create_session_factory(engine))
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
            await engine.dispose()

    app = FastAPI(title="santa", version="0.1.0", lifespan=lifespan)
    app.state.ctx = ctx
    app.state.engine = engine
    app.state.mcp = mcp_server
    register_error_handlers(app)
    for spec in specs:
        if spec.router is not None:
            app.include_router(spec.router, prefix="/api/v1")

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/health", tags=["health"])
    async def api_health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["health"])
    async def ready() -> JSONResponse:
        try:
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except Exception:
            logger.warning("База данных недоступна")
            return JSONResponse(status_code=503, content=error_payload("not_ready", "База данных недоступна"))
        return JSONResponse(status_code=200, content={"status": "ready"})

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )
    app.add_middleware(SecurityHeadersMiddleware, hsts=resolved.hsts)
    app.mount("/", McpAuthMiddleware(mcp_asgi, resolved.mcp_token.get_secret_value()))
    return app
