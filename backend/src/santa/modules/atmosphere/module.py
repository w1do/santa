from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.contracts import AtmosphereContract
from santa.core.module import ModuleSpec
from santa.modules.atmosphere.router import build_router
from santa.modules.atmosphere.service import AtmosphereService
from santa.modules.atmosphere.tools import register_tools


def build(ctx: AppContext) -> ModuleSpec:
    service = AtmosphereService(ctx)
    ctx.services.provide(AtmosphereContract, service)

    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context, service)

    return ModuleSpec(
        name="atmosphere",
        router=build_router(service),
        register_tools=bind_tools,
    )
