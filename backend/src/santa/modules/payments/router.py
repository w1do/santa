from typing import cast

from fastapi import APIRouter

from santa.api.deps import CurrentUser, SessionDep
from santa.core.app import AppContext
from santa.core.contracts import PaymentsContract
from santa.core.errors import AppError
from santa.core.schemas import PaymentStatusView


def build_router(ctx: AppContext) -> APIRouter:
    router = APIRouter(tags=["payments"])

    @router.get("/payments/{public_id}/status", response_model=PaymentStatusView)
    async def payment_status(public_id: str, user: CurrentUser, session: SessionDep) -> PaymentStatusView:
        found = ctx.services.find(PaymentsContract)
        if found is None:
            raise AppError("conflict", "Модуль платежей выключен", 409)
        payments = cast(PaymentsContract, found)
        return await payments.payment_status(session, user.id, public_id)

    return router
