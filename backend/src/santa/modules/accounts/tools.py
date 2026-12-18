from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from santa.core.app import AppContext
from santa.core.errors import AppError
from santa.core.mcp import register_tool
from santa.core.queries import resolve_user
from santa.modules.accounts.schemas import clean_contact, clean_email, clean_phone
from santa.modules.accounts.service import AccountService, AuthResult


def auth_payload(result: AuthResult, user_payload: dict[str, Any]) -> dict[str, Any]:
    return {"user": user_payload, "session_token": result.token}


def register_tools(mcp: FastMCP, ctx: AppContext, service: AccountService) -> None:
    tool = register_tool(mcp, ctx)

    @tool("auth_register", "Регистрирует участника по нику и email или телефону и отправляет код подтверждения.")
    async def auth_register(
        nickname: Annotated[str, Field(description="Уникальный ник, 2..50 символов")],
        email: Annotated[str | None, Field(description="Email участника")] = None,
        phone: Annotated[str | None, Field(description="Телефон участника")] = None,
    ) -> dict[str, Any]:
        cleaned_email = clean_email(email)
        cleaned_phone = clean_phone(phone)
        if cleaned_email is None and cleaned_phone is None:
            raise AppError("validation_failed", "Нужен email или телефон", 422)
        async with ctx.session_factory() as session:
            await service.register(session, nickname.strip(), cleaned_email, cleaned_phone)
        return {"status": "code_sent"}

    @tool("auth_login", "Отправляет код подтверждения на email или телефон участника.")
    async def auth_login(
        email: Annotated[str | None, Field(description="Email участника")] = None,
        phone: Annotated[str | None, Field(description="Телефон участника")] = None,
    ) -> dict[str, Any]:
        cleaned_email = clean_email(email)
        cleaned_phone = clean_phone(phone)
        if cleaned_email is None and cleaned_phone is None:
            raise AppError("validation_failed", "Нужен email или телефон", 422)
        async with ctx.session_factory() as session:
            await service.login(session, cleaned_email, cleaned_phone)
        return {"status": "code_sent"}

    @tool("auth_verify", "Проверяет код подтверждения контакта и выдаёт токен сессии.")
    async def auth_verify(
        contact: Annotated[str, Field(description="Email или телефон, на который отправлен код")],
        code: Annotated[str, Field(description="Шестизначный код подтверждения")],
    ) -> dict[str, Any]:
        try:
            cleaned_contact = clean_contact(contact)
        except ValueError as error:
            raise AppError("validation_failed", str(error), 422) from error
        async with ctx.session_factory() as session:
            result = await service.verify(session, cleaned_contact, code)
            me = await service.me(session, result.user)
        return auth_payload(result, me.model_dump(mode="json"))

    @tool("auth_logout", "Завершает сессию по токену.")
    async def auth_logout(
        session_token: Annotated[str, Field(description="Токен сессии из auth_verify")],
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            await service.logout(session, session_token)
        return {"logged_out": True}

    @tool("me_show", "Показывает личный кабинет участника: уровень, очки, тикеты, шанс и итоги.")
    async def me_show(
        contact: Annotated[str, Field(description="Email, телефон, ник или публичный ID участника")],
    ) -> dict[str, Any]:
        async with ctx.session_factory() as session:
            user = await resolve_user(session, contact)
            me = await service.me(session, user)
        return me.model_dump(mode="json")
