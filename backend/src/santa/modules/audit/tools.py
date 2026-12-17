from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from santa.core.app import AppContext
from santa.core.mcp import register_tool
from santa.modules.audit.service import AuditService


def register_tools(mcp: FastMCP, ctx: AppContext, service: AuditService) -> None:
    tool = register_tool(mcp, ctx)

    @tool("audit_list", "Показывает журнал действий проекта, новые записи первыми.")
    async def audit_list(
        cursor: Annotated[str | None, Field(description="Курсор следующей страницы")] = None,
        limit: Annotated[int, Field(description="Записей на странице, 1..100", ge=1, le=100)] = 20,
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            page = await service.page(session, cursor, limit)
        return page.model_dump(mode="json")
