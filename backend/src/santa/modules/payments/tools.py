from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from santa.core.app import AppContext
from santa.core.mcp import register_tool
from santa.modules.payments.provider import MockPaymentProvider
from santa.modules.payments.router import check_webhook_signature, process_webhook, webhook_signature


def register_tools(mcp: FastMCP, ctx: AppContext) -> None:
    if ctx.settings.env != "dev":
        return
    tool = register_tool(mcp, ctx)

    @tool("payments_mock_complete", "Проводит подписанное dev-событие оплаты через общий обработчик вебхука.")
    async def payments_mock_complete(
        payment_id: Annotated[str, Field(description="ID платежа")],
        status: Annotated[
            Literal["succeeded", "failed"],
            Field(description="Исход мока: succeeded или failed"),
        ] = "succeeded",
    ) -> dict[str, Any]:
        body = MockPaymentProvider().build_event(payment_id, status)
        check_webhook_signature(ctx, body, webhook_signature(ctx, body))
        async with ctx.session_factory() as session:
            response = await process_webhook(ctx, session, body)
        return response.model_dump(mode="json")
