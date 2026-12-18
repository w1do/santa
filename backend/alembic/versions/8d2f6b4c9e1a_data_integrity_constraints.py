from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "8d2f6b4c9e1a"
down_revision: str | None = "2f3b1a9c7d4e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ensure_no_orphan_donations() -> None:
    bind = op.get_bind()
    orphans = bind.execute(
        sa.text("SELECT count(*) FROM donations d LEFT JOIN payments p ON p.id = d.payment_id WHERE p.id IS NULL")
    ).scalar_one()
    if orphans:
        raise RuntimeError(
            f"Нельзя добавить FK donations.payment_id -> payments.id: найдено сирот {orphans}. "
            "Исправьте данные или удалите их вручную, миграция отменена."
        )


def upgrade() -> None:
    _ensure_no_orphan_donations()
    op.create_foreign_key(
        op.f("fk_donations_payment_id_payments"),
        "donations",
        "payments",
        ["payment_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.add_column("payments", sa.Column("provider_event_id", sa.String(length=128), nullable=True))
    op.create_unique_constraint(op.f("uq_payments_provider_event_id"), "payments", ["provider_event_id"])
    op.create_check_constraint(
        op.f("ck_payments_status"),
        "payments",
        "status IN ('pending', 'paid', 'failed')",
    )

    op.create_check_constraint(
        op.f("ck_gifts_status"),
        "gifts",
        "status IN ('assigned', 'unassigned')",
    )

    op.create_check_constraint(op.f("ck_payouts_status"), "payouts", "status IN ('mock')")
    op.alter_column(
        "payouts",
        "share",
        existing_type=sa.Float(),
        type_=sa.Numeric(6, 5),
        existing_nullable=False,
        postgresql_using="share::numeric(6,5)",
    )
    op.create_check_constraint(op.f("ck_payouts_share_range"), "payouts", "share >= 0 AND share <= 1")

    op.alter_column(
        "app_config",
        "prize_fund_share",
        existing_type=sa.Float(),
        type_=sa.Numeric(6, 5),
        existing_nullable=False,
        existing_server_default=None,
        postgresql_using="prize_fund_share::numeric(6,5)",
    )
    op.create_check_constraint(
        op.f("ck_app_config_prize_fund_share_range"),
        "app_config",
        "prize_fund_share >= 0 AND prize_fund_share <= 1",
    )

    op.alter_column(
        "audit_log",
        "actor_id",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=True,
        existing_server_default=None,
        postgresql_using="actor_id::bigint",
    )
    op.create_check_constraint(
        op.f("ck_audit_log_actor_type"),
        "audit_log",
        "actor_type IN ('user', 'admin', 'system', 'mcp')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_audit_log_actor_type"), "audit_log", type_="check")
    op.alter_column(
        "audit_log",
        "actor_id",
        existing_type=sa.BigInteger(),
        type_=sa.Integer(),
        existing_nullable=True,
        postgresql_using="actor_id::integer",
    )

    op.drop_constraint(op.f("ck_app_config_prize_fund_share_range"), "app_config", type_="check")
    op.alter_column(
        "app_config",
        "prize_fund_share",
        existing_type=sa.Numeric(6, 5),
        type_=sa.Float(),
        existing_nullable=False,
        postgresql_using="prize_fund_share::double precision",
    )

    op.drop_constraint(op.f("ck_payouts_share_range"), "payouts", type_="check")
    op.alter_column(
        "payouts",
        "share",
        existing_type=sa.Numeric(6, 5),
        type_=sa.Float(),
        existing_nullable=False,
        postgresql_using="share::double precision",
    )
    op.drop_constraint(op.f("ck_payouts_status"), "payouts", type_="check")

    op.drop_constraint(op.f("ck_gifts_status"), "gifts", type_="check")
    op.drop_constraint(op.f("ck_payments_status"), "payments", type_="check")
    op.drop_constraint(op.f("uq_payments_provider_event_id"), "payments", type_="unique")
    op.drop_column("payments", "provider_event_id")

    op.drop_constraint(op.f("fk_donations_payment_id_payments"), "donations", type_="foreignkey")
