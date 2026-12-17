from typing import Any

from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.mcp import register_tool
from santa.modules.atmosphere.service import AtmosphereService


def register_tools(mcp: FastMCP, ctx: AppContext, service: AtmosphereService) -> None:
    tool = register_tool(mcp, ctx)

    @tool("stats_show", "Показывает сборы, цель, атмосферу, фазу проекта, даты и онлайн.")
    async def stats_show() -> dict[str, Any]:
        async with ctx.session_factory() as session:
            stats = await service.stats(session)
        return stats.model_dump(mode="json")

    @tool("atmosphere_levels", "Возвращает таблицы глобальных и личных уровней с порогами и бонусами.")
    async def atmosphere_levels() -> dict[str, Any]:
        return {"tables": service.public_levels()}
