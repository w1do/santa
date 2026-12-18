import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, cast
from uuid import uuid4

from pydantic import SecretStr
from sqlalchemy import CursorResult, and_, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from santa.core.app import AppContext
from santa.core.audit import record_audit
from santa.core.contracts import Actor, AtmosphereContract
from santa.core.errors import AppError
from santa.core.events import UserRegistered
from santa.core.levels import neutral_profile
from santa.core.queries import normalize_email, normalize_phone
from santa.core.schemas import LevelView, MeView, TotalsView
from santa.core.security import hash_token, new_avatar_seed, new_csrf_token, new_token
from santa.core.time import utcnow
from santa.models import AuthChallenge, AuthSession, Donation, Gift, User
from santa.modules.accounts.schemas import clean_email, clean_nickname, clean_phone
from santa.modules.accounts.sender import ContactSender, LogContactSender, build_contact_sender

OTP_DIGITS = 6
OTP_SALT_BYTES = 16
OTP_KEY_LABEL = b"santa-otp"


def generate_otp() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(OTP_DIGITS))


def hash_otp(secret: str, salt: str, code: str) -> str:
    key = hmac.new(secret.encode(), OTP_KEY_LABEL, hashlib.sha256).digest()
    digest = hmac.new(key, f"{salt}:{code}".encode(), hashlib.sha256).hexdigest()
    return f"{salt}:{digest}"


def verify_otp(secret: str, stored: str, code: str) -> bool:
    salt, _, expected = stored.partition(":")
    if not salt or not expected:
        return False
    actual = hash_otp(secret, salt, code).partition(":")[2]
    return secrets.compare_digest(actual, expected)


@dataclass(frozen=True)
class AuthResult:
    user: User
    token: str
    csrf_token: str


class AccountService:
    def __init__(self, ctx: AppContext) -> None:
        self._ctx = ctx
        self._sender: ContactSender | None = build_contact_sender(ctx.settings)
        token = ctx.settings.mcp_token
        if token is None:
            self._otp_secret = ctx.settings.mcp_credentials()[0][0]
        else:
            self._otp_secret = token.get_secret_value() if isinstance(token, SecretStr) else str(token)

    async def register(
        self,
        session: AsyncSession,
        nickname: str,
        email: str | None,
        phone: str | None,
    ) -> User:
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
        user: User | None = None
        contact: str | None = None
        if email is not None:
            user = await self._find_user_by_email(session, email)
            if user is not None:
                contact = email
        if user is None and phone is not None:
            user = await self._find_user_by_phone(session, phone)
            if user is not None:
                contact = phone
        if user is None:
            contact = email if email is not None else phone
        if user is not None:
            return user
        await self._ensure_nickname_free(session, nickname, None)
        user = User(
            public_id=f"pending-{uuid4().hex[:16]}",
            nickname=nickname,
            email=email,
            phone=phone,
            avatar_seed=new_avatar_seed(),
            contact_verified_at=None,
        )
        session.add(user)
        await session.flush()
        user.public_id = f"Santa #{user.id}"
        await record_audit(
            self._ctx,
            session,
            Actor("user", user.id),
            "user_registered",
            "user",
            str(user.id),
            {"nickname": user.nickname},
        )
        if contact is None:
            raise AppError("validation_failed", "Нужен email или телефон", 422)
        await self._issue_challenge(session, contact)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            raise AppError("conflict", "Данные уже заняты", 409) from None
        return user

    async def login(self, session: AsyncSession, email: str | None, phone: str | None) -> None:
        contact = email if email is not None else phone
        if contact is None:
            raise AppError("validation_failed", "Нужен email или телефон", 422)
        user = (
            await self._find_user_by_email(session, contact)
            if "@" in contact
            else await self._find_user_by_phone(session, contact)
        )
        if user is None:
            return
        await self._issue_challenge(session, contact)
        await session.commit()

    async def verify(self, session: AsyncSession, contact: str, code: str) -> AuthResult:
        now = utcnow()
        challenge = await session.scalar(
            select(AuthChallenge)
            .where(AuthChallenge.contact == contact, AuthChallenge.consumed_at.is_(None))
            .order_by(AuthChallenge.id.desc())
            .limit(1)
            .with_for_update()
        )
        if (
            challenge is None
            or challenge.expires_at <= now
            or challenge.attempts >= self._ctx.settings.otp_max_attempts
        ):
            raise AppError("invalid_code", "Неверный или просроченный код", 400)
        if not verify_otp(self._otp_secret, challenge.code_hash, code):
            challenge.attempts += 1
            await session.commit()
            raise AppError("invalid_code", "Неверный или просроченный код", 400)
        challenge.consumed_at = now
        if "@" in contact:
            user = await self._find_user_by_email(session, contact)
        else:
            user = await self._find_user_by_phone(session, contact)
        if user is None:
            await session.commit()
            raise AppError("invalid_code", "Неверный или просроченный код", 400)
        first_verification = user.contact_verified_at is None
        if first_verification:
            user.contact_verified_at = now
        await self.ensure_admins(session, self._ctx.settings.admin_contacts)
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
        if first_verification:
            await self._ctx.bus.publish(UserRegistered(user_id=user.id))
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

    async def cleanup_expired_auth(self, session: AsyncSession) -> int:
        now = utcnow()
        consumed_before = now - timedelta(seconds=self._ctx.settings.otp_ttl_seconds)
        sessions_result = await session.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
        challenges_result = await session.execute(
            delete(AuthChallenge).where(
                or_(
                    AuthChallenge.expires_at <= now,
                    and_(
                        AuthChallenge.consumed_at.is_not(None),
                        AuthChallenge.consumed_at <= consumed_before,
                    ),
                )
            )
        )
        await session.commit()
        sessions_removed = cast(CursorResult[Any], sessions_result).rowcount or 0
        challenges_removed = cast(CursorResult[Any], challenges_result).rowcount or 0
        return int(sessions_removed) + int(challenges_removed)

    async def ensure_admins(self, session: AsyncSession, contacts: list[str]) -> None:
        emails: set[str] = set()
        phones: set[str] = set()
        for contact in contacts:
            cleaned = contact.strip()
            if not cleaned:
                continue
            if "@" in cleaned:
                emails.add(normalize_email(cleaned))
            else:
                phones.add(normalize_phone(cleaned).lower())
        conditions = []
        if emails:
            conditions.append(func.lower(User.email).in_(emails))
        if phones:
            conditions.append(func.lower(User.phone).in_(phones))
        if not conditions:
            await session.execute(update(User).where(User.is_admin.is_(True)).values(is_admin=False))
            return
        contact_condition = or_(*conditions)
        allowed_ids = set(
            await session.scalars(select(User.id).where(User.contact_verified_at.is_not(None), contact_condition))
        )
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

    async def _issue_challenge(self, session: AsyncSession, contact: str) -> None:
        if self._sender is None:
            raise AppError("contact_sender_unavailable", "Отправка кода подтверждения не настроена", 503)
        now = utcnow()
        latest = await session.scalar(
            select(AuthChallenge)
            .where(AuthChallenge.contact == contact, AuthChallenge.consumed_at.is_(None))
            .order_by(AuthChallenge.id.desc())
            .limit(1)
        )
        if latest is not None and now < latest.created_at + timedelta(seconds=self._ctx.settings.otp_resend_seconds):
            return
        await session.execute(
            update(AuthChallenge)
            .where(AuthChallenge.contact == contact, AuthChallenge.consumed_at.is_(None))
            .values(consumed_at=now)
        )
        code = generate_otp()
        salt = secrets.token_hex(OTP_SALT_BYTES)
        challenge = AuthChallenge(
            contact=contact,
            code_hash=hash_otp(self._otp_secret, salt, code),
            expires_at=now + timedelta(seconds=self._ctx.settings.otp_ttl_seconds),
            created_at=now,
        )
        session.add(challenge)
        await session.flush()
        await self._sender.send(contact, code)

    def dev_code(self, contact: str) -> str | None:
        if isinstance(self._sender, LogContactSender):
            return self._sender.last_code(contact)
        return None

    async def _find_user_by_email(self, session: AsyncSession, email: str) -> User | None:
        return await session.scalar(select(User).where(func.lower(User.email) == normalize_email(email)).limit(1))

    async def _find_user_by_phone(self, session: AsyncSession, phone: str) -> User | None:
        return await session.scalar(
            select(User).where(func.lower(User.phone) == normalize_phone(phone).lower()).limit(1)
        )

    async def _ensure_nickname_free(
        self,
        session: AsyncSession,
        nickname: str,
        current_user: User | None,
    ) -> None:
        taken_user = await session.scalar(select(User).where(func.lower(User.nickname) == nickname.lower()).limit(1))
        if taken_user is not None and (current_user is None or taken_user.id != current_user.id):
            raise AppError("nickname_taken", "Ник уже занят", 409)

    def _build_session(self, user_id: int, token: str, csrf_token: str) -> AuthSession:
        now = utcnow()
        return AuthSession(
            user_id=user_id,
            token_hash=hash_token(token),
            csrf_token=csrf_token,
            created_at=now,
            expires_at=now + timedelta(days=self._ctx.settings.session_ttl_days),
        )
