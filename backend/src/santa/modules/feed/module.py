from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.contracts import FeedContract
from santa.core.module import ModuleSpec
from santa.modules.feed.router import build_router
from santa.modules.feed.service import FeedService
from santa.modules.feed.tools import register_tools


def build(ctx: AppContext) -> ModuleSpec:
    service = FeedService(ctx)
    ctx.services.provide(FeedContract, service)

    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context, service)

    return ModuleSpec(
        name="feed",
        router=build_router(service),
        register_tools=bind_tools,
    )
