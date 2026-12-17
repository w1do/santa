from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.errors import AppError
from santa.models import AuthSession, User


def normalize_email(value: str) -> str:
    return value.strip().lower()


def normalize_phone(value: str) -> str:
    cleaned = value.strip().replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if cleaned and not cleaned.startswith("+"):
        cleaned = f"+{cleaned}"
    return cleaned


async def find_user_by_reference(session: AsyncSession, reference: str) -> User | None:
    cleaned = reference.strip()
    if not cleaned:
        return None
    lowered = cleaned.lower()
    statement = select(User).where(
        or_(
            func.lower(User.email) == normalize_email(cleaned),
            func.lower(User.phone) == normalize_phone(cleaned).lower(),
            func.lower(User.public_id) == lowered,
            func.lower(User.nickname) == lowered,
        )
    )
    return await session.scalar(statement.limit(1))


async def resolve_user(session: AsyncSession, reference: str) -> User:
    user = await find_user_by_reference(session, reference)
    if user is None:
        raise AppError("not_found", "Пользователь не найден", 404)
    return user


async def resolve_session(session: AsyncSession, token_hash: str) -> AuthSession | None:
    return await session.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))
