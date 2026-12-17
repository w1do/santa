from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from santa.core.app import AppContext
from santa.core.mcp import register_tool
from santa.modules.leaderboard.service import LeaderboardService


def register_tools(mcp: FastMCP, ctx: AppContext, service: LeaderboardService) -> None:
    tool = register_tool(mcp, ctx)

    @tool("leaderboard_show", "Показывает лидерборд по сумме, количеству подарков или индексу Санты.")
    async def leaderboard_show(
        board: Annotated[
            Literal["amount", "count", "santa_index"], Field(description="Борд: amount, count или santa_index")
        ] = "amount",
        limit: Annotated[int, Field(description="Мест в топе, 1..50", ge=1, le=50)] = 10,
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            view = await service.view(session, board, limit)
        return view.model_dump(mode="json")
