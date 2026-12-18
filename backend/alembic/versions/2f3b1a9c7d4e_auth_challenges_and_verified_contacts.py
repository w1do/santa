from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "2f3b1a9c7d4e"
down_revision: str | None = "995fc016bfc5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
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
    op.drop_column("payments", "outcome")


def downgrade() -> None:
    op.add_column("payments", sa.Column("outcome", sa.String(length=16), nullable=False, server_default="success"))
    op.drop_index(op.f("ix_auth_challenges_contact"), table_name="auth_challenges")
    op.drop_table("auth_challenges")
    op.drop_column("users", "contact_verified_at")
