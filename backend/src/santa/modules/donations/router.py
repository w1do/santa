from fastapi import APIRouter, Header, Query

from santa.api.deps import CurrentUser, SessionDep, enforce_rate_limit
from santa.core.app import AppContext
from santa.core.schemas import DonationCreatedView, DonationPage, ReceivedPage
from santa.modules.donations.schemas import DonationCreateRequest
from santa.modules.donations.service import DonationService


def build_router(service: DonationService, ctx: AppContext) -> APIRouter:
    router = APIRouter(tags=["donations"])

    @router.post("/donations", response_model=DonationCreatedView, status_code=201)
    async def create_donation(
        payload: DonationCreateRequest,
        user: CurrentUser,
        session: SessionDep,
        idempotency_key: str | None = Header(
            default=None,
            alias="Idempotency-Key",
            description="Ключ идемпотентности запроса, до 128 символов",
        ),
    ) -> DonationCreatedView:
        await enforce_rate_limit(
            ctx,
            f"donations:{user.id}",
            ctx.settings.rate_limit_donations_per_hour,
            3600.0,
        )
        return await service.create(
            session,
            user,
            payload.amount_minor,
            payload.message,
            idempotency_key,
            payload.return_url,
        )

    @router.get("/me/donations", response_model=DonationPage)
    async def my_donations(
        user: CurrentUser,
        session: SessionDep,
        cursor: str | None = Query(default=None, description="Курсор следующей страницы"),
        limit: int = Query(default=20, ge=1, le=100, description="Донатов на странице"),
    ) -> DonationPage:
        return await service.donations_page(session, user, cursor, limit)

    @router.get("/me/gifts/received", response_model=ReceivedPage)
    async def my_received_gifts(
        user: CurrentUser,
        session: SessionDep,
        cursor: str | None = Query(default=None, description="Курсор следующей страницы"),
        limit: int = Query(default=20, ge=1, le=100, description="Подарков на странице"),
    ) -> ReceivedPage:
        return await service.received_page(session, user, cursor, limit)

    return router
