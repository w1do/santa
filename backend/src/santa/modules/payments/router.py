from fastapi import APIRouter

from santa.api.deps import CurrentUser, SessionDep
from santa.core.app import AppContext
from santa.core.contracts import DonationsContract
from santa.core.errors import AppError
from santa.core.schemas import DonationConfirmView


def build_router(ctx: AppContext) -> APIRouter:
    router = APIRouter(tags=["payments"])

    @router.post("/payments/{payment_id}/confirm", response_model=DonationConfirmView)
    async def confirm_payment(payment_id: str, user: CurrentUser, session: SessionDep) -> DonationConfirmView:
        donations = ctx.services.find(DonationsContract)
        if donations is None:
            raise AppError("conflict", "Модуль донатов выключен", 409)
        result: DonationConfirmView = await donations.confirm(session, user, payment_id)
        return result

    return router
