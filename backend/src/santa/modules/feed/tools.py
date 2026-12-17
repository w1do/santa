from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from santa.core.app import AppContext
from santa.core.mcp import register_tool
from santa.core.queries import resolve_user
from santa.modules.feed.service import FeedService


def register_tools(mcp: FastMCP, ctx: AppContext, service: FeedService) -> None:
    tool = register_tool(mcp, ctx)

    @tool("feed_list", "Показывает публичную ленту подарков; получатель скрыт до раскрытия имён.")
    async def feed_list(
        cursor: Annotated[str | None, Field(description="Курсор следующей страницы")] = None,
        limit: Annotated[int, Field(description="Подарков на странице, 1..100", ge=1, le=100)] = 20,
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            page = await service.page(session, cursor, limit)
        return page.model_dump(mode="json")

    @tool("gifts_show", "Показывает подарок дарителю или получателю; имена скрыты до раскрытия.")
    async def gifts_show(
        gift_id: Annotated[int, Field(description="ID подарка", ge=1)],
        contact: Annotated[str, Field(description="Email, телефон, ник или публичный ID участника")],
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            user = await resolve_user(session, contact)
            detail = await service.gift_detail(session, user, gift_id)
        return detail.model_dump(mode="json")
