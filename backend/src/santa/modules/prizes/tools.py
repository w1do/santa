from typing import Any

from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.mcp import register_tool
from santa.modules.prizes.service import PrizesService


def register_tools(mcp: FastMCP, ctx: AppContext, service: PrizesService) -> None:
    tool = register_tool(mcp, ctx)

    @tool("payouts_list", "Показывает розыгрыш и моковые выплаты победителям.")
    async def payouts_list() -> dict[str, Any]:
        async with ctx.session_factory() as session:
            page = await service.payouts(session)
        return page.model_dump(mode="json")
