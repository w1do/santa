from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.contracts import Actor
from santa.core.pagination import parse_cursor
from santa.core.schemas import AuditItem, AuditPage
from santa.models import AuditLog

SENSITIVE_KEYWORDS = ("token", "secret", "password", "csrf")


def sanitize_payload(payload: dict[str, Any]) -> dict[str, object]:
    cleaned: dict[str, object] = {}
    for key, value in payload.items():
        if any(keyword in key.lower() for keyword in SENSITIVE_KEYWORDS):
            cleaned[key] = "***"
        else:
            cleaned[key] = value
    return cleaned


class AuditService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def record(
        self,
        session: AsyncSession,
        actor: Actor,
        action: str,
        entity_type: str | None = None,
        entity_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        entry = AuditLog(
            actor_type=actor.actor_type,
            actor_id=actor.actor_id,
            action=action[:64],
            entity_type=entity_type,
            entity_id=entity_id,
            payload=sanitize_payload(payload or {}),
        )
        session.add(entry)

    async def page(self, session: AsyncSession, cursor: str | None, limit: int) -> AuditPage:
        cursor_id = parse_cursor(cursor)
        statement = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit + 1)
        if cursor_id is not None:
            statement = statement.where(AuditLog.id < cursor_id)
        rows = list(await session.scalars(statement))
        page_rows = rows[:limit]
        next_cursor = str(page_rows[-1].id) if len(rows) > limit and page_rows else None
        items = [
            AuditItem(
                id=row.id,
                actor_type=row.actor_type,
                actor_id=row.actor_id,
                action=row.action,
                entity_type=row.entity_type,
                entity_id=row.entity_id,
                payload=dict(row.payload),
                created_at=row.created_at,
            )
            for row in page_rows
        ]
        return AuditPage(items=items, next_cursor=next_cursor)
