from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.contracts import AuditContract
from santa.core.module import ModuleSpec
from santa.modules.audit.router import build_router
from santa.modules.audit.service import AuditService
from santa.modules.audit.tools import register_tools


def build(ctx: AppContext) -> ModuleSpec:
    service = AuditService(ctx)
    ctx.services.provide(AuditContract, service)

    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context, service)

    return ModuleSpec(
        name="audit",
        router=build_router(service),
        register_tools=bind_tools,
    )
