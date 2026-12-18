from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from santa.core.app import AppContext
from santa.core.errors import AppError
from santa.core.mcp import register_tool
from santa.core.queries import resolve_user
from santa.modules.accounts.schemas import clean_email
from santa.modules.accounts.service import AccountService, AuthResult


def auth_payload(result: AuthResult, user_payload: dict[str, Any]) -> dict[str, Any]:
    return {"user": user_payload, "session_token": result.token}


def register_tools(mcp: FastMCP, ctx: AppContext, service: AccountService) -> None:
    tool = register_tool(mcp, ctx)

    @tool("auth_register", "Регистрирует участника в CMS по email и паролю и открывает сессию сайта.")
    async def auth_register(
        nickname: Annotated[str, Field(description="Уникальный ник, 2..50 символов")],
        email: Annotated[str, Field(description="Email участника")],
        password: Annotated[str, Field(description="Пароль, не короче 8 символов")],
    ) -> dict[str, Any]:
        cleaned_email = clean_email(email)
        if cleaned_email is None:
            raise AppError("validation_failed", "Нужен email", 422)
        async with ctx.session_factory() as session:
            result = await service.register(session, nickname.strip(), cleaned_email, password)
            me = await service.me(session, result.user)
        return auth_payload(result, me.model_dump(mode="json"))

    @tool("auth_login", "Входит участником по email и паролю CMS и открывает сессию сайта.")
    async def auth_login(
        email: Annotated[str, Field(description="Email участника")],
        password: Annotated[str, Field(description="Пароль участника")],
    ) -> dict[str, Any]:
        cleaned_email = clean_email(email)
        if cleaned_email is None:
            raise AppError("validation_failed", "Нужен email", 422)
        async with ctx.session_factory() as session:
            result = await service.login(session, cleaned_email, password)
            me = await service.me(session, result.user)
        return auth_payload(result, me.model_dump(mode="json"))

    @tool("auth_logout", "Завершает сессию по токену и отзывает её в CMS.")
    async def auth_logout(
        session_token: Annotated[str, Field(description="Токен сессии из auth_register или auth_login")],
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            await service.logout(session, session_token)
        return {"logged_out": True}

    @tool("me_show", "Показывает личный кабинет участника: уровень, очки, тикеты, шанс и итоги.")
    async def me_show(
        contact: Annotated[str, Field(description="Email, ник или публичный ID участника")],
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            user = await resolve_user(session, contact)
            me = await service.me(session, user)
        return me.model_dump(mode="json")
