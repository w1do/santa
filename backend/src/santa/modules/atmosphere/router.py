from fastapi import APIRouter

from santa.api.deps import SessionDep
from santa.core.schemas import StatsView
from santa.modules.atmosphere.service import AtmosphereService


def build_router(service: AtmosphereService) -> APIRouter:
    router = APIRouter(tags=["atmosphere"])

    @router.get("/stats", response_model=StatsView)
    async def stats(session: SessionDep) -> StatsView:
        return await service.stats(session)

    return router
