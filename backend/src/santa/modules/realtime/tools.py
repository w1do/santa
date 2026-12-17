from typing import Any

from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.mcp import register_tool


def register_tools(mcp: FastMCP, ctx: AppContext) -> None:
    tool = register_tool(mcp, ctx)

    @tool("realtime_status", "Показывает число активных WebSocket-подключений.")
    async def realtime_status() -> dict[str, Any]:
        return {"online": ctx.hub.online}
