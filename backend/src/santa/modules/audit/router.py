from fastapi import APIRouter, Query

from santa.api.deps import AdminUser, SessionDep
from santa.core.schemas import AuditPage
from santa.modules.audit.service import AuditService


def build_router(service: AuditService) -> APIRouter:
    router = APIRouter(prefix="/admin", tags=["admin"])

    @router.get("/audit", response_model=AuditPage)
    async def list_audit(
        _: AdminUser,
        session: SessionDep,
        cursor: str | None = Query(default=None, description="Курсор следующей страницы"),
        limit: int = Query(default=20, ge=1, le=100, description="Записей на странице"),
    ) -> AuditPage:
        return await service.page(session, cursor, limit)

    return router
