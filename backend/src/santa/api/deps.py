import ipaddress
import secrets
from collections.abc import AsyncIterator, Iterable
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.errors import AppError
from santa.core.queries import resolve_session
from santa.core.security import CSRF_COOKIE, CSRF_HEADER, SESSION_COOKIE, hash_token
from santa.core.time import utcnow
from santa.models import AuthSession, User
from santa.modules.cms.client import CmsError, CmsUnauthorizedError
from santa.modules.cms.mapping import to_app_error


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


IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


def parse_trusted_proxies(values: Iterable[str]) -> list[IPNetwork]:
    networks: list[IPNetwork] = []
    for value in values:
        try:
            networks.append(ipaddress.ip_network(value, strict=False))
        except ValueError:
            continue
    return networks


def is_trusted_address(address: str, networks: list[IPNetwork]) -> bool:
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped is not None:
        parsed = parsed.ipv4_mapped
    return any(parsed in network for network in networks)


def normalize_client_address(address: str) -> str:
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(parsed, ipaddress.IPv6Address):
        if parsed.ipv4_mapped is not None:
            return str(parsed.ipv4_mapped)
        return str(ipaddress.IPv6Network((parsed, 64), strict=False).network_address)
    return str(parsed)


def client_key(request: Request, trusted_proxies: Iterable[str] = ()) -> str:
    client = request.client
    peer = client.host if client is not None else "unknown"
    networks = parse_trusted_proxies(trusted_proxies)
    if not networks or not is_trusted_address(peer, networks):
        return normalize_client_address(peer)
    header = request.headers.get("x-forwarded-for", "")
    chain = [item.strip() for item in header.split(",") if item.strip()]
    for address in reversed(chain):
        if is_trusted_address(address, networks):
            continue
        return normalize_client_address(address)
    return normalize_client_address(peer)


async def enforce_rate_limit(ctx: AppContext, key: str, limit: int, window_seconds: float) -> None:
    if not await ctx.rate_limiter.allow(key, limit=limit, window_seconds=window_seconds):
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
    await verify_cms_session(get_context(request), session, row)
    return user


async def verify_cms_session(ctx: AppContext, session: AsyncSession, row: AuthSession) -> None:
    cipher = ctx.token_cipher
    if cipher is None or not row.cms_token_encrypted:
        ctx.cms_session_cache.discard(row.token_hash)
        await session.delete(row)
        await session.commit()
        raise AppError("unauthorized", "Сессия недействительна", 401)
    cached = ctx.cms_session_cache.get(row.token_hash)
    if cached is not None:
        return
    try:
        cms_token = cipher.decrypt(row.cms_token_encrypted)
    except ValueError:
        ctx.cms_session_cache.discard(row.token_hash)
        await session.delete(row)
        await session.commit()
        raise AppError("unauthorized", "Сессия недействительна", 401) from None
    try:
        cms_user = await ctx.cms.me(cms_token)
    except CmsUnauthorizedError:
        ctx.cms_session_cache.discard(row.token_hash)
        await session.delete(row)
        await session.commit()
        raise AppError("unauthorized", "Сессия CMS истекла, войдите заново", 401) from None
    except CmsError as error:
        raise to_app_error(error) from error
    if cms_user.blocked:
        raise AppError("user_blocked", "Пользователь заблокирован", 403)
    ctx.cms_session_cache.set(row.token_hash, cms_user)


CurrentUser = Annotated[User, Depends(current_user)]


async def require_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise AppError("forbidden", "Нужны права администратора", 403)
    return user


AdminUser = Annotated[User, Depends(require_admin)]
