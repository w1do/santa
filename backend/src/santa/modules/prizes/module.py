from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.contracts import PrizesContract
from santa.core.module import ModuleSpec
from santa.modules.prizes.service import PrizesService
from santa.modules.prizes.tools import register_tools


def build(ctx: AppContext) -> ModuleSpec:
    service = PrizesService(ctx)
    ctx.services.provide(PrizesContract, service)

    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context, service)

    async def draw_tick(context: AppContext) -> None:
        contract = context.services.find(PrizesContract)
        if contract is None:
            return
        async with context.session_factory() as session:
            await contract.draw_if_due(session)

    return ModuleSpec(
        name="prizes",
        register_tools=bind_tools,
        task=draw_tick,
    )
