from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from santa.core.time import utcnow
from santa.models import AuditLog, Donation, Draw, Gift, Payment, Payout, ResultsSnapshot, User


def make_user(nickname: str = "Integrity") -> User:
    return User(
        public_id=f"Santa #{uuid4().hex[:8]}",
        nickname=nickname,
        email=f"{uuid4().hex[:8]}@example.com",
        avatar_seed="seed",
        is_admin=False,
        is_blocked=False,
        personal_points=0.0,
        personal_level=1,
        contact_verified_at=utcnow(),
        created_at=utcnow(),
    )


def make_payment(user_id: int, status: str = "pending") -> Payment:
    return Payment(
        id=uuid4(),
        user_id=user_id,
        amount_minor=1000,
        message="",
        status=status,
        created_at=utcnow(),
    )


@pytest.mark.asyncio
async def test_donation_payment_foreign_key_rejects_orphan(app: FastAPI) -> None:
    async with app.state.ctx.session_factory() as session:
        user = make_user()
        session.add(user)
        await session.flush()
        session.add(
            Donation(
                user_id=user.id,
                payment_id=uuid4(),
                amount_minor=1000,
                message="",
                points=0.0,
                created_at=utcnow(),
            )
        )
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()


@pytest.mark.asyncio
async def test_status_checks_reject_invalid_values(app: FastAPI) -> None:
    async with app.state.ctx.session_factory() as session:
        user = make_user()
        session.add(user)
        snapshot = ResultsSnapshot(id=1, frozen_at=utcnow(), boards={})
        session.add(snapshot)
        await session.flush()
        draw = Draw(snapshot_id=1, total_pool_minor=1000, fund_minor=300, created_at=utcnow())
        session.add(draw)
        await session.flush()
        payment = make_payment(user.id, status="success")
        session.add(payment)
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with app.state.ctx.session_factory() as session:
        user = make_user()
        session.add(user)
        await session.flush()
        payment = make_payment(user.id)
        session.add(payment)
        await session.flush()
        donation = Donation(
            user_id=user.id,
            payment_id=payment.id,
            amount_minor=1000,
            message="",
            points=0.0,
            created_at=utcnow(),
        )
        session.add(donation)
        await session.flush()
        session.add(
            Gift(
                donation_id=donation.id,
                donor_id=user.id,
                amount_minor=1000,
                message="",
                status="sent",
                created_at=utcnow(),
            )
        )
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with app.state.ctx.session_factory() as session:
        user = make_user()
        session.add(user)
        snapshot = ResultsSnapshot(id=1, frozen_at=utcnow(), boards={})
        session.add(snapshot)
        await session.flush()
        draw = Draw(snapshot_id=1, total_pool_minor=1000, fund_minor=300, created_at=utcnow())
        session.add(draw)
        await session.flush()
        session.add(
            Payout(
                draw_id=draw.id,
                user_id=user.id,
                rank=1,
                share=Decimal("0.40"),
                amount_minor=120,
                status="paid",
                created_at=utcnow(),
            )
        )
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with app.state.ctx.session_factory() as session:
        session.add(
            AuditLog(
                actor_type="unknown",
                actor_id=1,
                action="test",
                payload={},
                created_at=utcnow(),
            )
        )
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()


@pytest.mark.asyncio
async def test_share_check_and_audit_actor_big_integer(app: FastAPI) -> None:
    async with app.state.ctx.session_factory() as session:
        user = make_user()
        session.add(user)
        snapshot = ResultsSnapshot(id=1, frozen_at=utcnow(), boards={})
        session.add(snapshot)
        await session.flush()
        draw = Draw(snapshot_id=1, total_pool_minor=1000, fund_minor=300, created_at=utcnow())
        session.add(draw)
        await session.flush()
        session.add(
            Payout(
                draw_id=draw.id,
                user_id=user.id,
                rank=1,
                share=Decimal("1.5"),
                amount_minor=120,
                status="mock",
                created_at=utcnow(),
            )
        )
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with app.state.ctx.session_factory() as session:
        user = make_user()
        session.add(user)
        snapshot = ResultsSnapshot(id=1, frozen_at=utcnow(), boards={})
        session.add(snapshot)
        await session.flush()
        draw = Draw(snapshot_id=1, total_pool_minor=1000, fund_minor=300, created_at=utcnow())
        session.add(draw)
        await session.flush()
        payout = Payout(
            draw_id=draw.id,
            user_id=user.id,
            rank=1,
            share=Decimal("0.40"),
            amount_minor=120,
            status="mock",
            created_at=utcnow(),
        )
        session.add(payout)
        big_actor = 2**31 + 12345
        session.add(
            AuditLog(
                actor_type="system",
                actor_id=big_actor,
                action="big_actor",
                payload={},
                created_at=utcnow(),
            )
        )
        await session.commit()
        await session.refresh(payout)
        assert isinstance(payout.share, Decimal)
        assert payout.share == Decimal("0.40000")
        audit = await session.scalar(select(AuditLog).where(AuditLog.action == "big_actor"))
        assert audit is not None
        assert audit.actor_id == big_actor
