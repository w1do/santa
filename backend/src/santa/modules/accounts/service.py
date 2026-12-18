from dataclasses import dataclass
from datetime import timedelta
from typing import Any, cast
from uuid import uuid4

import structlog
from sqlalchemy import CursorResult, delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.audit import record_audit
from santa.core.contracts import Actor, AtmosphereContract
from santa.core.errors import AppError
from santa.core.events import UserRegistered
from santa.core.levels import neutral_profile
from santa.core.queries import normalize_email
from santa.core.schemas import LevelView, MeView, TotalsView
from santa.core.security import hash_token, new_avatar_seed, new_csrf_token, new_token
from santa.core.time import utcnow
from santa.models import AuthSession, Donation, Gift, User
from santa.modules.accounts.schemas import clean_email, clean_nickname
from santa.modules.cms.client import CmsAuthResult, CmsError, CmsUser
from santa.modules.cms.mapping import to_app_error

logger = structlog.get_logger("santa.accounts")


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
        email: str,
        password: str,
    ) -> AuthResult:
        try:
            cleaned_nickname = clean_nickname(nickname)
            cleaned_email = clean_email(email)
        except ValueError as error:
            raise AppError("validation_failed", str(error), 422) from error
        if cleaned_email is None:
            raise AppError("validation_failed", "Нужен email", 422)
        if len(password) < 8:
            raise AppError("validation_failed", "Пароль — не короче 8 символов", 422)
        known_email = await self._find_user_by_email(session, cleaned_email)
        if known_email is None and await self._nickname_taken(session, cleaned_nickname):
            raise AppError("nickname_taken", "Ник уже занят", 409)
        try:
            result = await self._ctx.cms.register(cleaned_email, password, cleaned_nickname)
        except CmsError as error:
            raise to_app_error(error, auth_action="register") from error
        return await self._establish(session, result, nickname=cleaned_nickname, new_user_nickname=cleaned_nickname)

    async def login(self, session: AsyncSession, email: str, password: str) -> AuthResult:
        try:
            cleaned_email = clean_email(email)
        except ValueError as error:
            raise AppError("validation_failed", str(error), 422) from error
        if cleaned_email is None:
            raise AppError("validation_failed", "Нужен email", 422)
        if not password:
            raise AppError("validation_failed", "Нужен пароль", 422)
        try:
            result = await self._ctx.cms.login(cleaned_email, password)
        except CmsError as error:
            raise to_app_error(error, auth_action="login") from error
        fallback_nickname = result.user.name.strip() or cleaned_email.split("@", 1)[0]
        return await self._establish(session, result, nickname=fallback_nickname, new_user_nickname=None)

    async def _establish(
        self,
        session: AsyncSession,
        result: CmsAuthResult,
        *,
        nickname: str,
        new_user_nickname: str | None,
    ) -> AuthResult:
        cms_user = result.user
        if cms_user.blocked:
            raise AppError("user_blocked", "Пользователь заблокирован", 403)
        if not cms_user.id:
            raise AppError("cms_error", "CMS не вернула ID пользователя", 502)
        email = normalize_email(cms_user.email) if cms_user.email else ""
        user = await self._find_by_cms_id(session, cms_user.id)
        created = False
        if user is None and email:
            user = await self._find_user_by_email(session, email)
            if user is not None and user.cms_user_id not in (None, cms_user.id):
                user = None
        if user is None:
            if new_user_nickname is not None:
                if await self._nickname_taken(session, new_user_nickname):
                    raise AppError("nickname_taken", "Ник уже занят", 409)
                chosen_nickname = new_user_nickname
            else:
                chosen_nickname = await self._choose_nickname(session, nickname, cms_user)
            try:
                chosen_nickname = clean_nickname(chosen_nickname)
            except ValueError:
                chosen_nickname = await self._choose_nickname(session, f"Santa{cms_user.id}"[:50], cms_user)
            user = User(
                public_id=f"pending-{uuid4().hex[:16]}",
                nickname=chosen_nickname,
                email=email or None,
                cms_user_id=cms_user.id,
                avatar_seed=new_avatar_seed(),
                is_admin=self._is_admin_email(email),
            )
            session.add(user)
            try:
                await session.flush()
            except IntegrityError:
                await session.rollback()
                raise AppError("conflict", "Данные уже заняты", 409) from None
            user.public_id = f"Santa #{user.id}"
            created = True
            await record_audit(
                self._ctx,
                session,
                Actor("user", user.id),
                "user_registered",
                "user",
                str(user.id),
                {"nickname": user.nickname},
            )
        else:
            if user.cms_user_id is None:
                user.cms_user_id = cms_user.id
            if email:
                user.email = email
            user.is_admin = self._is_admin_email(user.email or "")
        token = new_token()
        csrf_token = new_csrf_token()
        try:
            cms_encrypted = self._encrypt_cms_token(result.token)
        except ValueError as error:
            raise AppError("cms_error", "Не удалось сохранить сессию CMS", 503) from error
        session.add(self._build_session(user.id, token, csrf_token, cms_encrypted))
        await record_audit(
            self._ctx,
            session,
            Actor("user", user.id),
            "user_logged_in",
            "user",
            str(user.id),
        )
        await session.commit()
        if created:
            await self._ctx.bus.publish(UserRegistered(user_id=user.id))
        return AuthResult(user=user, token=token, csrf_token=csrf_token)

    async def logout(self, session: AsyncSession, token: str) -> None:
        row = await session.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
        if row is None:
            raise AppError("not_found", "Сессия не найдена", 404)
        user_id = row.user_id
        self._ctx.cms_session_cache.discard(row.token_hash)
        if row.cms_token_encrypted:
            try:
                cms_token = self._decrypt_cms_token(row.cms_token_encrypted)
                await self._ctx.cms.logout(cms_token)
            except Exception:
                logger.warning("Не удалось завершить сессию в CMS", user_id=user_id)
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

    async def cleanup_expired_auth(self, session: AsyncSession) -> int:
        now = utcnow()
        result = await session.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
        await session.commit()
        return int(cast(CursorResult[Any], result).rowcount or 0)

    async def ensure_admins(self, session: AsyncSession, contacts: list[str]) -> None:
        emails = {normalize_email(contact) for contact in contacts if "@" in contact.strip()}
        if not emails:
            await session.execute(update(User).where(User.is_admin.is_(True)).values(is_admin=False))
            return
        allowed_ids = set(await session.scalars(select(User.id).where(func.lower(User.email).in_(emails))))
        if allowed_ids:
            await session.execute(
                update(User).where(User.is_admin.is_(True), User.id.not_in(allowed_ids)).values(is_admin=False)
            )
            await session.execute(
                update(User).where(User.id.in_(allowed_ids), User.is_admin.is_(False)).values(is_admin=True)
            )
        else:
            await session.execute(update(User).where(User.is_admin.is_(True)).values(is_admin=False))

    async def me(self, session: AsyncSession, user: User) -> MeView:
        atmosphere = self._ctx.services.find(AtmosphereContract)
        if atmosphere is not None:
            profile = await atmosphere.profile(session, user)
        else:
            active_count = await session.scalar(select(func.count(User.id)).where(User.is_blocked.is_(False)))
            profile = neutral_profile(user, int(active_count or 0))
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

    async def _find_by_cms_id(self, session: AsyncSession, cms_user_id: str) -> User | None:
        return await session.scalar(select(User).where(User.cms_user_id == cms_user_id).limit(1))

    async def _find_user_by_email(self, session: AsyncSession, email: str) -> User | None:
        return await session.scalar(select(User).where(func.lower(User.email) == normalize_email(email)).limit(1))

    async def _choose_nickname(self, session: AsyncSession, candidate: str, cms_user: CmsUser) -> str:
        cleaned = candidate.strip() or f"Santa{cms_user.id}"
        base = cleaned[:50]
        if not await self._nickname_taken(session, base):
            return base
        suffix = str(cms_user.id)[-6:] or uuid4().hex[:6]
        first = f"{base[: 50 - len(suffix) - 1]}-{suffix}"
        if not await self._nickname_taken(session, first):
            return first
        return f"Santa-{uuid4().hex[:12]}"

    async def _nickname_taken(self, session: AsyncSession, nickname: str) -> bool:
        taken = await session.scalar(select(User.id).where(func.lower(User.nickname) == nickname.lower()).limit(1))
        return taken is not None

    def _is_admin_email(self, email: str) -> bool:
        cleaned = normalize_email(email)
        if not cleaned:
            return False
        return any(
            cleaned == normalize_email(contact) for contact in self._ctx.settings.admin_contacts if "@" in contact
        )

    def _encrypt_cms_token(self, token: str) -> str:
        cipher = self._ctx.token_cipher
        if cipher is None:
            raise ValueError("Шифрование токена CMS не настроено")
        return cipher.encrypt(token)

    def _decrypt_cms_token(self, encrypted: str) -> str:
        cipher = self._ctx.token_cipher
        if cipher is None:
            raise ValueError("Шифрование токена CMS не настроено")
        return cipher.decrypt(encrypted)

    def _build_session(self, user_id: int, token: str, csrf_token: str, cms_token_encrypted: str) -> AuthSession:
        now = utcnow()
        return AuthSession(
            user_id=user_id,
            token_hash=hash_token(token),
            csrf_token=csrf_token,
            cms_token_encrypted=cms_token_encrypted,
            created_at=now,
            expires_at=now + timedelta(days=self._ctx.settings.session_ttl_days),
        )
