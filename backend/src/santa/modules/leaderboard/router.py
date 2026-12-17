from typing import Literal

from fastapi import APIRouter, Query

from santa.api.deps import SessionDep
from santa.core.schemas import LeaderboardView
from santa.modules.leaderboard.service import LeaderboardService


def build_router(service: LeaderboardService) -> APIRouter:
    router = APIRouter(tags=["leaderboard"])

    @router.get("/leaderboard", response_model=LeaderboardView)
    async def leaderboard(
        session: SessionDep,
        board: Literal["amount", "count", "santa_index"] = Query(default="amount", description="Борд"),
        limit: int = Query(default=10, ge=1, le=50, description="Мест в топе"),
    ) -> LeaderboardView:
        return await service.view(session, board, limit)

    return router
