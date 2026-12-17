from datetime import datetime
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from santa.core.app import AppContext
from santa.core.contracts import Actor
from santa.core.errors import AppError
from santa.core.mcp import register_tool
from santa.modules.admin.schemas import AdminConfigUpdateRequest
from santa.modules.admin.service import AdminService

MCP_ACTOR = Actor("mcp", None)


def require_confirmation(confirm: bool, action: str) -> None:
    if not confirm:
        raise AppError(
            "confirmation_required",
            "Нужно подтверждение: передайте confirm=true",
            400,
            {"action": action},
        )


def register_tools(mcp: FastMCP, ctx: AppContext, service: AdminService) -> None:
    tool = register_tool(mcp, ctx)

    @tool("admin_users_list", "Показывает пользователей с поиском по нику, контакту или публичному ID.")
    async def admin_users_list(
        search: Annotated[str | None, Field(description="Поиск по нику, email, телефону или ID")] = None,
        cursor: Annotated[str | None, Field(description="Курсор следующей страницы")] = None,
        limit: Annotated[int, Field(description="Пользователей на странице, 1..100", ge=1, le=100)] = 20,
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            page = await service.list_users(session, search, cursor, limit)
        return page.model_dump(mode="json")

    @tool(
        "admin_user_block",
        "Блокирует пользователя: он не может донатить и выпадает из получателей. Нужен confirm=true.",
    )
    async def admin_user_block(
        user_id: Annotated[int, Field(description="ID пользователя", ge=1)],
        reason: Annotated[str, Field(description="Причина блокировки", min_length=1, max_length=255)],
        confirm: Annotated[bool, Field(description="true — подтвердить блокировку")] = False,
    ) -> dict[str, Any]:
        require_confirmation(confirm, "admin_user_block")
        async with ctx.session_factory() as session:
            view = await service.block_user(session, MCP_ACTOR, user_id, reason)
        return view.model_dump(mode="json")

    @tool("admin_user_unblock", "Снимает блокировку пользователя и возвращает его в пул получателей.")
    async def admin_user_unblock(
        user_id: Annotated[int, Field(description="ID пользователя", ge=1)],
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            view = await service.unblock_user(session, MCP_ACTOR, user_id)
        return view.model_dump(mode="json")

    @tool("admin_donations_list", "Показывает все донаты с дарителями, подарками и получателями.")
    async def admin_donations_list(
        cursor: Annotated[str | None, Field(description="Курсор следующей страницы")] = None,
        limit: Annotated[int, Field(description="Донатов на странице, 1..100", ge=1, le=100)] = 20,
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            page = await service.list_donations(session, cursor, limit)
        return page.model_dump(mode="json")

    @tool("admin_config_show", "Показывает даты приёма донатов, розыгрыша, долю фонда, цель и минимальный донат.")
    async def admin_config_show() -> dict[str, Any]:
        async with ctx.session_factory() as session:
            config = await service.get_config(session)
        return config.model_dump(mode="json")

    @tool("admin_config_update", "Меняет даты, долю призового фонда, цель и минимальный донат.")
    async def admin_config_update(
        donations_start: Annotated[datetime, Field(description="Старт приёма донатов, ISO 8601 с часовым поясом")],
        deadline: Annotated[datetime, Field(description="Дедлайн приёма донатов, ISO 8601 с часовым поясом")],
        reveal_at: Annotated[datetime, Field(description="Раскрытие имён, ISO 8601 с часовым поясом")],
        draw_at: Annotated[datetime, Field(description="Розыгрыш призов, ISO 8601 с часовым поясом")],
        prize_fund_share: Annotated[float, Field(description="Доля призового фонда от пула, 0..1")],
        goal_minor: Annotated[int, Field(description="Цель сбора в копейках", gt=0)],
        min_donation_minor: Annotated[int, Field(description="Минимальный донат в копейках", gt=0)],
    ) -> dict[str, Any]:
        payload = AdminConfigUpdateRequest(
            donations_start=donations_start,
            deadline=deadline,
            reveal_at=reveal_at,
            draw_at=draw_at,
            prize_fund_share=prize_fund_share,
            goal_minor=goal_minor,
            min_donation_minor=min_donation_minor,
        )
        async with ctx.session_factory() as session:
            config = await service.update_config(session, MCP_ACTOR, payload)
        return config.model_dump(mode="json")

    @tool("admin_results_freeze", "Фиксирует результаты лидерборда. Нужен confirm=true.")
    async def admin_results_freeze(
        confirm: Annotated[bool, Field(description="true — подтвердить фиксацию")] = False,
    ) -> dict[str, Any]:
        require_confirmation(confirm, "admin_results_freeze")
        async with ctx.session_factory() as session:
            response = await service.freeze_results(session, MCP_ACTOR)
        return response.model_dump(mode="json")

    @tool("admin_draw", "Проводит розыгрыш призового фонда и создаёт моковые выплаты. Нужен confirm=true.")
    async def admin_draw(
        confirm: Annotated[bool, Field(description="true — подтвердить розыгрыш")] = False,
    ) -> dict[str, Any]:
        require_confirmation(confirm, "admin_draw")
        async with ctx.session_factory() as session:
            response = await service.draw(session, MCP_ACTOR)
        return response.model_dump(mode="json")
