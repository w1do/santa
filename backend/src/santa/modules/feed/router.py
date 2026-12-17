from fastapi import APIRouter, Query

from santa.api.deps import CurrentUser, SessionDep
from santa.core.schemas import FeedPage, GiftDetail
from santa.modules.feed.service import FeedService


def build_router(service: FeedService) -> APIRouter:
    router = APIRouter(tags=["feed"])

    @router.get("/feed", response_model=FeedPage)
    async def feed(
        session: SessionDep,
        cursor: str | None = Query(default=None, description="Курсор следующей страницы"),
        limit: int = Query(default=20, ge=1, le=100, description="Подарков на странице"),
    ) -> FeedPage:
        return await service.page(session, cursor, limit)

    @router.get("/gifts/{gift_id}", response_model=GiftDetail)
    async def gift(gift_id: int, user: CurrentUser, session: SessionDep) -> GiftDetail:
        return await service.gift_detail(session, user, gift_id)

    return router
