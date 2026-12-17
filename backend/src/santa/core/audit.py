from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.contracts import Actor, AuditContract


async def record_audit(
    ctx: AppContext,
    session: AsyncSession,
    actor: Actor,
    action: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    audit = ctx.services.find(AuditContract)
    if audit is None:
        return
    await audit.record(session, actor, action, entity_type=entity_type, entity_id=entity_id, payload=payload)


async def record_audit_isolated(
    ctx: AppContext,
    actor: Actor,
    action: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    audit = ctx.services.find(AuditContract)
    if audit is None:
        return
    async with ctx.session_factory() as session:
        await audit.record(session, actor, action, entity_type=entity_type, entity_id=entity_id, payload=payload)
        await session.commit()
