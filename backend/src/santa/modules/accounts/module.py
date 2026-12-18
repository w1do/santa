import time

import structlog
from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.module import ModuleSpec
from santa.modules.accounts.router import build_router
from santa.modules.accounts.service import AccountService
from santa.modules.accounts.tools import register_tools

logger = structlog.get_logger("santa.accounts")


def build(ctx: AppContext) -> ModuleSpec:
    service = AccountService(ctx)
    last_cleanup: float | None = None

    async def apply_admin_contacts(context: AppContext) -> None:
        async with context.session_factory() as session:
            await service.ensure_admins(session, context.settings.admin_contacts)
            await session.commit()

    async def cleanup_expired_auth(context: AppContext) -> None:
        nonlocal last_cleanup
        interval = context.settings.auth_cleanup_interval_seconds
        now = time.monotonic()
        if last_cleanup is not None and interval > 0 and now - last_cleanup < interval:
            return
        last_cleanup = now
        async with context.session_factory() as session:
            removed = await service.cleanup_expired_auth(session)
        if removed:
            logger.info("Удалены истёкшие auth-записи", count=removed)

    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context, service)

    return ModuleSpec(
        name="accounts",
        router=build_router(service, ctx),
        register_tools=bind_tools,
        startup=apply_admin_contacts,
        task=cleanup_expired_auth,
    )
