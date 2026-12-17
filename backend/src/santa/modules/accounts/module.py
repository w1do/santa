from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.module import ModuleSpec
from santa.modules.accounts.router import build_router
from santa.modules.accounts.service import AccountService
from santa.modules.accounts.tools import register_tools


def build(ctx: AppContext) -> ModuleSpec:
    service = AccountService(ctx)

    async def apply_admin_contacts(context: AppContext) -> None:
        if not context.settings.admin_contacts:
            return
        async with context.session_factory() as session:
            await service.ensure_admins(session, context.settings.admin_contacts)
            await session.commit()

    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context, service)

    return ModuleSpec(
        name="accounts",
        router=build_router(service, ctx),
        register_tools=bind_tools,
        startup=apply_admin_contacts,
    )
