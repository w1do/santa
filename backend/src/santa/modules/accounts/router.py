from fastapi import APIRouter, Request, Response

from santa.api.deps import CurrentUser, SessionDep, client_key, enforce_rate_limit, extract_token
from santa.core.app import AppContext
from santa.core.schemas import MeView
from santa.core.security import CSRF_COOKIE, SESSION_COOKIE
from santa.modules.accounts.schemas import AuthResponse, LoginRequest, RegisterRequest
from santa.modules.accounts.service import AccountService, AuthResult
from santa.settings import Settings


def apply_session_cookies(response: Response, settings: Settings, result: AuthResult) -> None:
    max_age = settings.session_ttl_days * 86400
    response.set_cookie(
        SESSION_COOKIE,
        result.token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        result.csrf_token,
        max_age=max_age,
        httponly=False,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )


def build_router(service: AccountService, ctx: AppContext) -> APIRouter:
    router = APIRouter(tags=["accounts"])

    @router.post("/auth/register", response_model=AuthResponse)
    async def register(
        payload: RegisterRequest,
        request: Request,
        response: Response,
        session: SessionDep,
    ) -> AuthResponse:
        await enforce_rate_limit(
            ctx,
            f"auth:{client_key(request, ctx.settings.trusted_proxies)}",
            ctx.settings.rate_limit_auth_per_minute,
            60.0,
        )
        result = await service.register(session, payload.nickname, payload.email, payload.password)
        apply_session_cookies(response, ctx.settings, result)
        return AuthResponse(user=await service.me(session, result.user))

    @router.post("/auth/login", response_model=AuthResponse)
    async def login(
        payload: LoginRequest,
        request: Request,
        response: Response,
        session: SessionDep,
    ) -> AuthResponse:
        await enforce_rate_limit(
            ctx,
            f"auth:{client_key(request, ctx.settings.trusted_proxies)}",
            ctx.settings.rate_limit_auth_per_minute,
            60.0,
        )
        result = await service.login(session, payload.email, payload.password)
        apply_session_cookies(response, ctx.settings, result)
        return AuthResponse(user=await service.me(session, result.user))

    @router.post("/auth/logout", status_code=204)
    async def logout(request: Request, response: Response, _user: CurrentUser, session: SessionDep) -> None:
        token, _ = extract_token(request)
        if token is not None:
            await service.logout(session, token)
        response.delete_cookie(SESSION_COOKIE, path="/")
        response.delete_cookie(CSRF_COOKIE, path="/")

    @router.get("/me", response_model=MeView)
    async def me(user: CurrentUser, session: SessionDep) -> MeView:
        return await service.me(session, user)

    return router
