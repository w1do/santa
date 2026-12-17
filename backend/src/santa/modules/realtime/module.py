from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.contracts import AtmosphereContract, FeedContract, LeaderboardContract
from santa.core.events import (
    AtmosphereLevelReached,
    DonationConfirmed,
    DrawCompleted,
    EventBus,
    ResultsFrozen,
)
from santa.core.module import ModuleSpec
from santa.modules.realtime.router import build_router
from santa.modules.realtime.tools import register_tools

BOARDS: tuple[str, ...] = ("amount", "count", "santa_index")
LEADERBOARD_LIMIT = 10


async def broadcast_leaderboards(ctx: AppContext) -> None:
    leaderboard = ctx.services.find(LeaderboardContract)
    if leaderboard is None:
        return
    async with ctx.session_factory() as session:
        for board in BOARDS:
            view = await leaderboard.view(session, board, LEADERBOARD_LIMIT)
            payload = {
                "type": "leaderboard",
                "board": board,
                "items": [item.model_dump(mode="json") for item in view.items],
            }
            await ctx.hub.broadcast(payload)


async def broadcast_snapshot(ctx: AppContext, feed_gift_id: int | None = None) -> None:
    async with ctx.session_factory() as session:
        atmosphere = ctx.services.find(AtmosphereContract)
        if atmosphere is not None:
            stats = await atmosphere.stats(session)
            await ctx.hub.broadcast({"type": "stats", "data": stats.model_dump(mode="json")})
        if feed_gift_id is not None:
            feed = ctx.services.find(FeedContract)
            if feed is not None:
                item = await feed.item(session, feed_gift_id)
                if item is not None:
                    await ctx.hub.broadcast({"type": "feed", "item": item.model_dump(mode="json")})
    await broadcast_leaderboards(ctx)


def build(ctx: AppContext) -> ModuleSpec:
    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context)

    def bind_events(bus: EventBus, context: AppContext) -> None:
        async def on_donation_confirmed(event: DonationConfirmed) -> None:
            await broadcast_snapshot(context, feed_gift_id=event.gift_id)

        async def on_atmosphere_level(event: AtmosphereLevelReached) -> None:
            await context.hub.broadcast(
                {
                    "type": "atmosphere_level",
                    "level": event.level,
                    "name": event.name,
                    "global_bonus": event.global_bonus,
                }
            )

        async def on_results_frozen(_: ResultsFrozen) -> None:
            await broadcast_leaderboards(context)

        async def on_draw_completed(_: DrawCompleted) -> None:
            await broadcast_snapshot(context)

        bus.subscribe(DonationConfirmed, on_donation_confirmed)
        bus.subscribe(AtmosphereLevelReached, on_atmosphere_level)
        bus.subscribe(ResultsFrozen, on_results_frozen)
        bus.subscribe(DrawCompleted, on_draw_completed)

    return ModuleSpec(
        name="realtime",
        router=build_router(ctx),
        register_tools=bind_tools,
        register_events=bind_events,
    )
