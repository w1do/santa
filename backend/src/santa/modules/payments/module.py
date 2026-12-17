from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.contracts import PaymentsContract
from santa.core.module import ModuleSpec
from santa.modules.payments.router import build_router
from santa.modules.payments.service import PaymentService
from santa.modules.payments.tools import register_tools


def build(ctx: AppContext) -> ModuleSpec:
    service = PaymentService(ctx)
    ctx.services.provide(PaymentsContract, service)

    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context)

    return ModuleSpec(
        name="payments",
        router=build_router(ctx),
        register_tools=bind_tools,
    )
