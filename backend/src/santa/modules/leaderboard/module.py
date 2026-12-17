from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.contracts import LeaderboardContract
from santa.core.module import ModuleSpec
from santa.modules.leaderboard.router import build_router
from santa.modules.leaderboard.service import LeaderboardService
from santa.modules.leaderboard.tools import register_tools


def build(ctx: AppContext) -> ModuleSpec:
    service = LeaderboardService(ctx)
    ctx.services.provide(LeaderboardContract, service)

    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context, service)

    async def freeze_tick(context: AppContext) -> None:
        contract = context.services.find(LeaderboardContract)
        if contract is None:
            return
        async with context.session_factory() as session:
            await contract.freeze_if_due(session)

    return ModuleSpec(
        name="leaderboard",
        router=build_router(service),
        register_tools=bind_tools,
        task=freeze_tick,
    )
