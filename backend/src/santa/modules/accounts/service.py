from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.audit import record_audit
from santa.core.contracts import Actor, AtmosphereContract, UserAtmosphereProfile
from santa.core.errors import AppError
from santa.core.events import UserRegistered
from santa.core.levels import next_personal_level, personal_level_by_number
from santa.core.queries import normalize_email, normalize_phone
from santa.core.schemas import LevelView, MeView, TotalsView
from santa.core.security import hash_token, new_avatar_seed, new_csrf_token, new_token
from santa.core.time import utcnow
from santa.models import AuthSession, Donation, Gift, User
from santa.modules.accounts.schemas import clean_email, clean_nickname, clean_phone


@dataclass(frozen=True)
class AuthResult:
    user: User
    token: str
    csrf_token: str


class AccountService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx

    async def register(
        self,
        session: AsyncSession,
        nickname: str,
        email: str | None,
        phone: str | None,
    ) -> AuthResult:
        try:
            cleaned_nickname = clean_nickname(nickname)
            cleaned_email = clean_email(email)
            cleaned_phone = clean_phone(phone)
        except ValueError as error:
            raise AppError("validation_failed", str(error), 422) from error
        if cleaned_email is None and cleaned_phone is None:
            raise AppError("validation_failed", "Нужен email или телефон", 422)
        nickname = cleaned_nickname
        email = cleaned_email
        phone = cleaned_phone
        await self._ensure_free(session, nickname, email, phone)
        user = User(
            public_id=f"pending-{uuid4().hex[:16]}",
            nickname=nickname,
            email=email,
            phone=phone,
            avatar_seed=new_avatar_seed(),
        )
        session.add(user)
        await session.flush()
        user.public_id = f"Santa #{user.id}"
        token = new_token()
        csrf_token = new_csrf_token()
        auth_session = self._build_session(user.id, token, csrf_token)
        session.add(auth_session)
        await record_audit(
            self._ctx,
            session,
            Actor("user", user.id),
            "user_registered",
            "user",
            str(user.id),
            {"nickname": user.nickname},
        )
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            await self._ensure_free(session, nickname, email, phone)
            raise AppError("conflict", "Данные уже заняты", 409) from None
        await self._ctx.bus.publish(UserRegistered(user_id=user.id))
        return AuthResult(user=user, token=token, csrf_token=csrf_token)

    async def login(self, session: AsyncSession, email: str | None, phone: str | None) -> AuthResult:
        conditions = []
        if email is not None:
            conditions.append(func.lower(User.email) == normalize_email(email))
        if phone is not None:
            conditions.append(func.lower(User.phone) == normalize_phone(phone).lower())
        user = await session.scalar(select(User).where(*conditions).limit(1))
        if user is None:
            raise AppError("not_found", "Пользователь с таким контактом не найден", 404)
        token = new_token()
        csrf_token = new_csrf_token()
        session.add(self._build_session(user.id, token, csrf_token))
        await record_audit(
            self._ctx,
            session,
            Actor("user", user.id),
            "user_logged_in",
            "user",
            str(user.id),
        )
        await session.commit()
        return AuthResult(user=user, token=token, csrf_token=csrf_token)

    async def logout(self, session: AsyncSession, token: str) -> None:
        row = await session.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
        if row is None:
            raise AppError("not_found", "Сессия не найдена", 404)
        user_id = row.user_id
        await session.delete(row)
        await record_audit(
            self._ctx,
            session,
            Actor("user", user_id),
            "user_logged_out",
            "user",
            str(user_id),
        )
        await session.commit()

    async def ensure_admins(self, session: AsyncSession, contacts: list[str]) -> None:
        for contact in contacts:
            cleaned = contact.strip()
            if not cleaned:
                continue
            if "@" in cleaned:
                condition = func.lower(User.email) == normalize_email(cleaned)
            else:
                condition = func.lower(User.phone) == normalize_phone(cleaned).lower()
            user = await session.scalar(select(User).where(condition).limit(1))
            if user is not None and not user.is_admin:
                user.is_admin = True

    async def me(self, session: AsyncSession, user: User) -> MeView:
        atmosphere = self._ctx.services.find(AtmosphereContract)
        if atmosphere is not None:
            profile = await atmosphere.profile(session, user)
        else:
            profile = await self._fallback_profile(session, user)
        donated = await session.scalar(
            select(func.coalesce(func.sum(Donation.amount_minor), 0)).where(Donation.user_id == user.id)
        )
        sent = await session.scalar(select(func.count(Gift.id)).where(Gift.donor_id == user.id))
        received = await session.scalar(select(func.count(Gift.id)).where(Gift.recipient_id == user.id))
        return MeView(
            id=user.id,
            public_id=user.public_id,
            nickname=user.nickname,
            avatar_seed=user.avatar_seed,
            is_admin=user.is_admin,
            is_blocked=user.is_blocked,
            level=LevelView(
                number=profile.level,
                name=profile.level_name,
                badge=profile.badge,
                personal_mult=profile.personal_mult,
            ),
            points=profile.points,
            next_level_points=profile.next_level_points,
            tickets=profile.tickets,
            chance=profile.chance,
            totals=TotalsView(
                donated_minor=int(donated or 0),
                gifts_sent=int(sent or 0),
                gifts_received=int(received or 0),
            ),
        )

    async def _fallback_profile(self, session: AsyncSession, user: User) -> UserAtmosphereProfile:
        level = personal_level_by_number(user.personal_level)
        next_level = next_personal_level(user.personal_level)
        active_count = await session.scalar(select(func.count(User.id)).where(User.is_blocked.is_(False)))
        base_chance = 1 / active_count if active_count else 0.0
        return UserAtmosphereProfile(
            points=user.personal_points,
            level=level.number,
            level_name=level.name,
            badge=level.name,
            personal_mult=level.mult,
            next_level_points=next_level.threshold if next_level is not None else None,
            tickets=user.personal_points * level.mult,
            chance=min(1.0, base_chance * level.mult),
        )

    def _build_session(self, user_id: int, token: str, csrf_token: str) -> AuthSession:
        now = utcnow()
        return AuthSession(
            user_id=user_id,
            token_hash=hash_token(token),
            csrf_token=csrf_token,
            created_at=now,
            expires_at=now + timedelta(days=self._ctx.settings.session_ttl_days),
        )

    async def _ensure_free(
        self,
        session: AsyncSession,
        nickname: str,
        email: str | None,
        phone: str | None,
    ) -> None:
        if email is not None:
            taken = await session.scalar(select(User.id).where(func.lower(User.email) == normalize_email(email)))
            if taken is not None:
                raise AppError("contact_taken", "Контакт уже зарегистрирован", 409)
        if phone is not None:
            taken = await session.scalar(
                select(User.id).where(func.lower(User.phone) == normalize_phone(phone).lower())
            )
            if taken is not None:
                raise AppError("contact_taken", "Контакт уже зарегистрирован", 409)
        taken_nickname = await session.scalar(select(User.id).where(func.lower(User.nickname) == nickname.lower()))
        if taken_nickname is not None:
            raise AppError("nickname_taken", "Ник уже занят", 409)
