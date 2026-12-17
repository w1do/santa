from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.module import ModuleSpec
from santa.modules.admin.router import build_router
from santa.modules.admin.service import AdminService
from santa.modules.admin.tools import register_tools


def build(ctx: AppContext) -> ModuleSpec:
    service = AdminService(ctx)

    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context, service)

    return ModuleSpec(
        name="admin",
        router=build_router(service),
        register_tools=bind_tools,
    )
