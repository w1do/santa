from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from santa.core.app import AppContext
from santa.core.mcp import register_tool
from santa.core.queries import resolve_user
from santa.modules.donations.schemas import MAX_MESSAGE_LENGTH
from santa.modules.donations.service import DonationService


def register_tools(mcp: FastMCP, ctx: AppContext, service: DonationService) -> None:
    tool = register_tool(mcp, ctx)

    @tool("donations_create", "Создаёт моковый платёж на донат; донат и подарок появятся после payments_confirm.")
    async def donations_create(
        contact: Annotated[str, Field(description="Email, телефон, ник или публичный ID дарителя")],
        amount_minor: Annotated[int, Field(description="Сумма доната в копейках, целое число", gt=0)],
        message: Annotated[
            str, Field(description="Сообщение дарителю, до 500 символов", max_length=MAX_MESSAGE_LENGTH)
        ] = "",
        outcome: Annotated[
            Literal["success", "fail"], Field(description="Исход мокового платежа при подтверждении")
        ] = "success",
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            user = await resolve_user(session, contact)
            result = await service.create(session, user, amount_minor, message, outcome)
        return result.model_dump(mode="json")

    @tool("me_donations", "Показывает донаты участника с подарками, новые первыми.")
    async def me_donations(
        contact: Annotated[str, Field(description="Email, телефон, ник или публичный ID участника")],
        cursor: Annotated[str | None, Field(description="Курсор следующей страницы")] = None,
        limit: Annotated[int, Field(description="Донатов на странице, 1..100", ge=1, le=100)] = 20,
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            user = await resolve_user(session, contact)
            page = await service.donations_page(session, user, cursor, limit)
        return page.model_dump(mode="json")

    @tool("me_gifts_received", "Показывает полученные подарки участника; даритель скрыт до раскрытия имён.")
    async def me_gifts_received(
        contact: Annotated[str, Field(description="Email, телефон, ник или публичный ID участника")],
        cursor: Annotated[str | None, Field(description="Курсор следующей страницы")] = None,
        limit: Annotated[int, Field(description="Подарков на странице, 1..100", ge=1, le=100)] = 20,
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            user = await resolve_user(session, contact)
            page = await service.received_page(session, user, cursor, limit)
        return page.model_dump(mode="json")
