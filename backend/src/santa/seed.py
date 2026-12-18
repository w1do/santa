import asyncio
import sys
from typing import Any

import structlog
from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from santa.core.app import AppContext
from santa.core.config import get_config
from santa.core.contracts import PaymentsContract
from santa.core.db import create_engine, create_session_factory
from santa.core.logs import configure_logging
from santa.core.module import load_modules
from santa.core.queries import find_user_by_reference
from santa.core.time import utcnow
from santa.models import Donation, User
from santa.modules.accounts.service import AccountService
from santa.modules.donations.service import DonationService
from santa.settings import Settings

logger = structlog.get_logger("santa.seed")
PREDICTABLE_ADMIN_CONTACT = "admin@santa.local"


class _EnvironmentProbe(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SANTA_", env_file=".env", extra="ignore")

    env: str = "prod"


def seed_admin_contacts(settings: Settings) -> list[str]:
    raw: list[str] = []
    if settings.demo_admin_contact:
        raw = [settings.demo_admin_contact]
    elif settings.admin_contacts:
        raw = list(settings.admin_contacts)
    contacts = [contact.strip() for contact in raw if contact and contact.strip()]
    if not contacts:
        raise RuntimeError(
            "Сид требует явный контакт администратора: задайте SANTA_DEMO_ADMIN_CONTACT или SANTA_ADMIN_CONTACTS"
        )
    if any(contact.lower() == PREDICTABLE_ADMIN_CONTACT for contact in contacts):
        raise RuntimeError(f"Контакт администратора {PREDICTABLE_ADMIN_CONTACT} запрещён: задайте явный контакт")
    return contacts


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


def demo_amounts(index: int) -> tuple[int, ...]:
    if index < 6:
        return (100_000, 200_000, 50_000, 30_000)
    return (50_000, 30_000, 150_000)


async def seed_demo(ctx: AppContext) -> dict[str, int]:
    if ctx.settings.env != "dev":
        raise RuntimeError("Сид доступен только при SANTA_ENV=dev")
    admin_contacts = seed_admin_contacts(ctx.settings)
    accounts = AccountService(ctx)
    donations = DonationService(ctx)
    payments = ctx.services.find(PaymentsContract)
    if payments is None:
        raise RuntimeError("Модуль платежей не загружен")
    async with ctx.session_factory() as session:
        await get_config(session)
        await session.commit()
    users_created = 0
    donations_created = 0
    for index, nickname in enumerate(DEMO_NICKNAMES):
        async with ctx.session_factory() as session:
            user = await find_user_by_reference(session, nickname)
            if user is None:
                email = f"demo{index + 1}@santa.local"
                user = await accounts.register(session, nickname, email, None)
                user.contact_verified_at = utcnow()
                await session.commit()
                user_id = user.id
                users_created += 1
            else:
                if user.contact_verified_at is None:
                    user.contact_verified_at = utcnow()
                    await session.commit()
                user_id = user.id
            existing = await session.scalar(select(func.count(Donation.id)).where(Donation.user_id == user_id))
            if existing:
                continue
            donor = await session.get(User, user_id)
            if donor is None:
                continue
            for gift_index, amount_minor in enumerate(demo_amounts(index)):
                message = DEMO_MESSAGES[(index + gift_index) % len(DEMO_MESSAGES)]
                created = await donations.create(session, donor, amount_minor, message)
                outcome = await payments.apply_webhook(session, created.payment_id, "succeeded")
                await donations.fulfill(
                    session,
                    outcome.payment_id,
                    outcome.user_id,
                    outcome.amount_minor,
                    outcome.message,
                )
                donations_created += 1
    async with ctx.session_factory() as session:
        await accounts.ensure_admins(session, admin_contacts)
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
    if _EnvironmentProbe().env != "dev":
        print("Сид доступен только при SANTA_ENV=dev", file=sys.stderr)
        raise SystemExit(1)
    try:
        settings = Settings.model_validate({})
    except ValidationError as error:
        print(
            f"Некорректная конфигурация Settings: проверьте переменные SANTA_* ({error.error_count()} ошибок)",
            file=sys.stderr,
        )
        raise SystemExit(1) from error
    try:
        seed_admin_contacts(settings)
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error
    ctx, engine = build_seed_context(settings)
    try:
        summary: dict[str, Any] = await seed_demo(ctx)
        logger.info("Итог сида", **summary)
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error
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
