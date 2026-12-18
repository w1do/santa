from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b7c9d1e2f3a4"
down_revision: str | None = "8d2f6b4c9e1a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index(op.f("ix_auth_challenges_contact"), table_name="auth_challenges")
    op.drop_table("auth_challenges")
    op.drop_column("users", "contact_verified_at")
    op.drop_index("ux_users_phone_lower", table_name="users")
    op.drop_column("users", "phone")
    op.add_column("users", sa.Column("cms_user_id", sa.String(length=64), nullable=True))
    op.create_index("ux_users_cms_user_id", "users", ["cms_user_id"], unique=True)

    op.add_column("auth_sessions", sa.Column("cms_token_encrypted", sa.Text(), nullable=True))

    op.drop_constraint(op.f("uq_payments_provider_event_id"), "payments", type_="unique")
    op.drop_column("payments", "provider_event_id")
    op.drop_constraint(op.f("ck_payments_status"), "payments", type_="check")
    op.create_check_constraint(
        op.f("ck_payments_status"),
        "payments",
        "status IN ('pending', 'paid', 'failed', 'expired')",
    )
    op.add_column("payments", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
    op.add_column("payments", sa.Column("plan_code", sa.String(length=64), nullable=True))
    op.add_column("payments", sa.Column("cms_subscription_id", sa.String(length=64), nullable=True))
    op.add_column("payments", sa.Column("cms_payment_id", sa.String(length=128), nullable=True))
    op.add_column("payments", sa.Column("redirect_url", sa.String(length=2048), nullable=True))
    op.add_column(
        "payments",
        sa.Column("cms_cancel_pending", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("payments", sa.Column("cms_canceled_at", sa.DateTime(timezone=True), nullable=True))
    op.alter_column("payments", "cms_cancel_pending", server_default=None)
    op.create_unique_constraint(op.f("uq_payments_cms_payment_id"), "payments", ["cms_payment_id"])
    op.create_unique_constraint(
        "uq_payments_user_idempotency_key",
        "payments",
        ["user_id", "idempotency_key"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_payments_user_idempotency_key", "payments", type_="unique")
    op.drop_constraint(op.f("uq_payments_cms_payment_id"), "payments", type_="unique")
    op.drop_column("payments", "cms_canceled_at")
    op.drop_column("payments", "cms_cancel_pending")
    op.drop_column("payments", "redirect_url")
    op.drop_column("payments", "cms_payment_id")
    op.drop_column("payments", "cms_subscription_id")
    op.drop_column("payments", "plan_code")
    op.drop_column("payments", "idempotency_key")
    op.drop_constraint(op.f("ck_payments_status"), "payments", type_="check")
    op.create_check_constraint(
        op.f("ck_payments_status"),
        "payments",
        "status IN ('pending', 'paid', 'failed')",
    )
    op.add_column("payments", sa.Column("provider_event_id", sa.String(length=128), nullable=True))
    op.create_unique_constraint(op.f("uq_payments_provider_event_id"), "payments", ["provider_event_id"])

    op.drop_column("auth_sessions", "cms_token_encrypted")

    op.drop_index("ux_users_cms_user_id", table_name="users")
    op.drop_column("users", "cms_user_id")
    op.add_column("users", sa.Column("phone", sa.String(length=20), nullable=True))
    op.create_index("ux_users_phone_lower", "users", [sa.literal_column("lower(phone)")], unique=True)
    op.add_column("users", sa.Column("contact_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "auth_challenges",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("contact", sa.String(length=255), nullable=False),
        sa.Column("code_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_challenges")),
    )
    op.create_index(op.f("ix_auth_challenges_contact"), "auth_challenges", ["contact"], unique=False)
