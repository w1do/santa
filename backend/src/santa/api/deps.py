import secrets
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.errors import AppError
from santa.core.queries import resolve_session
from santa.core.security import CSRF_COOKIE, CSRF_HEADER, SESSION_COOKIE, hash_token
from santa.core.time import utcnow
from santa.models import User


def get_context(request: Request) -> AppContext:
    ctx: AppContext = request.app.state.ctx
    return ctx


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    ctx = get_context(request)
    async with ctx.session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


ContextDep = Annotated[AppContext, Depends(get_context)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def client_key(request: Request) -> str:
    client = request.client
    return client.host if client is not None else "unknown"


def enforce_rate_limit(ctx: AppContext, key: str, limit: int, window_seconds: float) -> None:
    if not ctx.rate_limiter.allow(key, limit=limit, window_seconds=window_seconds):
        raise AppError("rate_limited", "Слишком много запросов", 429, {"window_seconds": window_seconds})


def extract_token(request: Request) -> tuple[str | None, bool]:
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip(), False
    cookie_value = request.cookies.get(SESSION_COOKIE)
    if cookie_value:
        return cookie_value, True
    return None, False


def check_csrf(request: Request) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    header_value = request.headers.get(CSRF_HEADER, "")
    cookie_value = request.cookies.get(CSRF_COOKIE, "")
    if not header_value or not cookie_value or not secrets.compare_digest(header_value, cookie_value):
        raise AppError("csrf_failed", "Неверный CSRF-токен", 403)


async def current_user(request: Request, session: SessionDep) -> User:
    token, from_cookie = extract_token(request)
    if token is None:
        raise AppError("unauthorized", "Требуется вход", 401)
    if from_cookie:
        check_csrf(request)
    row = await resolve_session(session, hash_token(token))
    if row is None or row.expires_at <= utcnow():
        raise AppError("unauthorized", "Сессия недействительна", 401)
    user = await session.get(User, row.user_id)
    if user is None:
        raise AppError("unauthorized", "Сессия недействительна", 401)
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def require_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise AppError("forbidden", "Нужны права администратора", 403)
    return user


AdminUser = Annotated[User, Depends(require_admin)]
