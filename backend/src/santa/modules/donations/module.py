from mcp.server.fastmcp import FastMCP

from santa.core.app import AppContext
from santa.core.contracts import DonationsContract
from santa.core.events import EventBus, UserBlocked, UserRegistered, UserUnblocked
from santa.core.module import ModuleSpec
from santa.modules.donations.router import build_router
from santa.modules.donations.service import DonationService
from santa.modules.donations.tools import register_tools


def build(ctx: AppContext) -> ModuleSpec:
    service = DonationService(ctx)
    ctx.services.provide(DonationsContract, service)

    def bind_tools(mcp: FastMCP, context: AppContext) -> None:
        register_tools(mcp, context, service)

    def bind_events(bus: EventBus, context: AppContext) -> None:
        async def assign_pending_on_join(event: UserRegistered | UserUnblocked) -> None:
            contract = context.services.find(DonationsContract)
            if contract is None:
                return
            async with context.session_factory() as session:
                await contract.assign_pending(session)
                await session.commit()

        async def reassign_on_block(event: UserBlocked) -> None:
            contract = context.services.find(DonationsContract)
            if contract is None:
                return
            async with context.session_factory() as session:
                await contract.reassign_from_blocked(session, event.user_id)
                await session.commit()

        bus.subscribe(UserRegistered, assign_pending_on_join)
        bus.subscribe(UserUnblocked, assign_pending_on_join)
        bus.subscribe(UserBlocked, reassign_on_block)

    return ModuleSpec(
        name="donations",
        router=build_router(service, ctx),
        register_tools=bind_tools,
        register_events=bind_events,
    )
