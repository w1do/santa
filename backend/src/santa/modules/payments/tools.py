from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from santa.core.app import AppContext
from santa.core.contracts import DonationsContract
from santa.core.errors import AppError
from santa.core.mcp import register_tool
from santa.core.queries import resolve_user
from santa.core.schemas import DonationConfirmView


def register_tools(mcp: FastMCP, ctx: AppContext) -> None:
    tool = register_tool(mcp, ctx)

    @tool("payments_confirm", "Подтверждает моковый платёж и создаёт донат с подарком.")
    async def payments_confirm(
        contact: Annotated[str, Field(description="Email, телефон, ник или публичный ID дарителя")],
        payment_id: Annotated[str, Field(description="ID платежа из donations_create")],
    ) -> dict[str, Any]:
        donations = ctx.services.find(DonationsContract)
        if donations is None:
            raise AppError("conflict", "Модуль донатов выключен", 409)
        async with ctx.session_factory() as session:
            user = await resolve_user(session, contact)
            result: DonationConfirmView = await donations.confirm(session, user, payment_id)
        return result.model_dump(mode="json")
