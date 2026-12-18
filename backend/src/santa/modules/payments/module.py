import structlog

from santa.core.app import AppContext
from santa.core.contracts import PaymentsContract
from santa.core.module import ModuleSpec
from santa.modules.payments.router import build_router
from santa.modules.payments.service import PaymentService

logger = structlog.get_logger("santa.payments")


def build(ctx: AppContext) -> ModuleSpec:
    service = PaymentService(ctx)
    ctx.services.provide(PaymentsContract, service)

    async def reconcile_payments(context: AppContext) -> None:
        async with context.session_factory() as session:
            processed = await service.reconcile_pending(session)
        if processed:
            logger.info("Сверены платежи CMS", count=processed)

    return ModuleSpec(
        name="payments",
        router=build_router(ctx),
        task=reconcile_payments,
    )
