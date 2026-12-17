from fastapi import APIRouter, Query

from santa.api.deps import AdminUser, SessionDep
from santa.core.contracts import Actor
from santa.core.schemas import PayoutPage
from santa.modules.admin.schemas import (
    AdminConfigUpdateRequest,
    AdminConfigView,
    AdminDonationPage,
    AdminUserPage,
    AdminUserView,
    BlockRequest,
    DrawResponse,
    FreezeResponse,
)
from santa.modules.admin.service import AdminService


def build_router(service: AdminService) -> APIRouter:
    router = APIRouter(prefix="/admin", tags=["admin"])

    @router.get("/users", response_model=AdminUserPage)
    async def users(
        _admin: AdminUser,
        session: SessionDep,
        search: str | None = Query(default=None, max_length=100, description="Поиск по нику, контакту или ID"),
        cursor: str | None = Query(default=None, description="Курсор следующей страницы"),
        limit: int = Query(default=20, ge=1, le=100, description="Пользователей на странице"),
    ) -> AdminUserPage:
        return await service.list_users(session, search, cursor, limit)

    @router.post("/users/{user_id}/block", response_model=AdminUserView)
    async def block_user(
        user_id: int,
        payload: BlockRequest,
        admin: AdminUser,
        session: SessionDep,
    ) -> AdminUserView:
        return await service.block_user(session, Actor("admin", admin.id), user_id, payload.reason)

    @router.post("/users/{user_id}/unblock", response_model=AdminUserView)
    async def unblock_user(user_id: int, admin: AdminUser, session: SessionDep) -> AdminUserView:
        return await service.unblock_user(session, Actor("admin", admin.id), user_id)

    @router.get("/donations", response_model=AdminDonationPage)
    async def donations(
        _admin: AdminUser,
        session: SessionDep,
        cursor: str | None = Query(default=None, description="Курсор следующей страницы"),
        limit: int = Query(default=20, ge=1, le=100, description="Донатов на странице"),
    ) -> AdminDonationPage:
        return await service.list_donations(session, cursor, limit)

    @router.get("/config", response_model=AdminConfigView)
    async def get_config(_admin: AdminUser, session: SessionDep) -> AdminConfigView:
        return await service.get_config(session)

    @router.put("/config", response_model=AdminConfigView)
    async def update_config(
        payload: AdminConfigUpdateRequest,
        admin: AdminUser,
        session: SessionDep,
    ) -> AdminConfigView:
        return await service.update_config(session, Actor("admin", admin.id), payload)

    @router.post("/results/freeze", response_model=FreezeResponse)
    async def freeze_results(admin: AdminUser, session: SessionDep) -> FreezeResponse:
        return await service.freeze_results(session, Actor("admin", admin.id))

    @router.post("/draw", response_model=DrawResponse)
    async def draw(admin: AdminUser, session: SessionDep) -> DrawResponse:
        return await service.draw(session, Actor("admin", admin.id))

    @router.get("/payouts", response_model=PayoutPage)
    async def payouts(_admin: AdminUser, session: SessionDep) -> PayoutPage:
        return await service.payouts(session)

    return router
