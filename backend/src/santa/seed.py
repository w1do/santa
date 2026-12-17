import asyncio
import sys
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from santa.core.app import AppContext
from santa.core.config import get_config
from santa.core.db import create_engine, create_session_factory
from santa.core.logs import configure_logging
from santa.core.module import load_modules
from santa.core.queries import find_user_by_reference
from santa.models import Donation, User
from santa.modules.accounts.service import AccountService
from santa.modules.donations.service import DonationService
from santa.settings import Settings

logger = structlog.get_logger("santa.seed")

DEMO_NICKNAMES: tuple[str, ...] = (
    "DmitryFX",
    "AlexGame",
    "Katyusha",
    "DenisAI",
    "DevMax",
    "Den4ik",
    "MaxPower",
    "Snegurochka",
    "DedMoroz",
    "MarinaK",
    "IvanPetrov",
    "Petya",
    "Olya",
    "Sasha",
    "Yulya",
)
DEMO_MESSAGES: tuple[str, ...] = (
    "С наступающим!",
    "От души!",
    "Пусть сбудется мечта!",
    "С Новым годом!",
    "Ты лучший!",
    "Пусть всё получится!",
)
DEMO_ADMIN_NICKNAME = "Admin"
DEMO_ADMIN_CONTACT = "admin@santa.local"


def demo_amounts(index: int) -> tuple[int, ...]:
    if index < 6:
        return (100_000, 200_000, 50_000, 30_000)
    return (50_000, 30_000, 150_000)


async def ensure_admin(ctx: AppContext, accounts: AccountService, contact: str) -> None:
    async with ctx.session_factory() as session:
        existing = await find_user_by_reference(session, contact)
        if existing is None:
            nickname = DEMO_ADMIN_NICKNAME
            if await find_user_by_reference(session, nickname) is not None:
                nickname = f"{DEMO_ADMIN_NICKNAME}{abs(sum(map(ord, contact))) % 10000}"
            email = contact if "@" in contact else None
            phone = None if email is not None else contact
            result = await accounts.register(session, nickname, email, phone)
            user = await session.get(User, result.user.id)
            if user is not None:
                user.is_admin = True
        elif not existing.is_admin:
            existing.is_admin = True
        await session.commit()


async def seed_demo(ctx: AppContext) -> dict[str, int]:
    accounts = AccountService(ctx)
    donations = DonationService(ctx)
    async with ctx.session_factory() as session:
        await get_config(session)
        await session.commit()
    contact = ctx.settings.admin_contacts[0] if ctx.settings.admin_contacts else DEMO_ADMIN_CONTACT
    await ensure_admin(ctx, accounts, contact)
    users_created = 0
    donations_created = 0
    for index, nickname in enumerate(DEMO_NICKNAMES):
        async with ctx.session_factory() as session:
            user = await find_user_by_reference(session, nickname)
            if user is None:
                email = f"demo{index + 1}@santa.local"
                result = await accounts.register(session, nickname, email, None)
                user_id = result.user.id
                users_created += 1
            else:
                user_id = user.id
            existing = await session.scalar(select(func.count(Donation.id)).where(Donation.user_id == user_id))
            if existing:
                continue
            donor = await session.get(User, user_id)
            if donor is None:
                continue
            for gift_index, amount_minor in enumerate(demo_amounts(index)):
                message = DEMO_MESSAGES[(index + gift_index) % len(DEMO_MESSAGES)]
                created = await donations.create(session, donor, amount_minor, message, "success")
                await donations.confirm(session, donor, created.payment_id)
                donations_created += 1
    async with ctx.session_factory() as session:
        await accounts.ensure_admins(session, ctx.settings.admin_contacts)
        await session.commit()
    summary = {
        "users_created": users_created,
        "donations_created": donations_created,
        "demo_users": len(DEMO_NICKNAMES),
    }
    logger.info("Сид-демо завершён", **summary)
    return summary


def build_seed_context(settings: Settings) -> tuple[AppContext, AsyncEngine]:
    configure_logging(settings.log_level)
    engine = create_engine(settings)
    ctx = AppContext(settings=settings, session_factory=create_session_factory(engine))
    load_modules(ctx)
    return ctx, engine


async def main() -> None:
    settings = Settings.model_validate({})
    ctx, engine = build_seed_context(settings)
    try:
        summary: dict[str, Any] = await seed_demo(ctx)
        logger.info("Итог сида", **summary)
    except (OSError, SQLAlchemyError) as error:
        print(
            f"Не удалось подключиться к базе данных: проверьте SANTA_DATABASE_URL ({type(error).__name__})",
            file=sys.stderr,
        )
        raise SystemExit(1) from error
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
