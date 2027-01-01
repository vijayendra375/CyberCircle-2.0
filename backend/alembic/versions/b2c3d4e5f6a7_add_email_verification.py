"""add email verification fields to users

Phase 2: email ownership verification. Existing users receive an explicit
unverified state during the additive migration; new registrations also
start unverified. The column is added with a temporary default so existing
rows are backfilled. The default is removed in a separate operation so
SQLite batch table recreation copies the populated value correctly.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: str | None = "a1b2c3d4e5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Keep this separate from batch_alter_table: SQLite's batch operation
    # rebuilds the table and would copy NULL into the new NOT NULL column if
    # the temporary default were removed before the existing rows are copied.
    op.add_column(
        "users",
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.alter_column("is_verified", server_default=None)
        batch_op.add_column(
            sa.Column("verification_token_hash", sa.String(length=64), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "verification_token_expires_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("verification_token_expires_at")
        batch_op.drop_column("verification_token_hash")
        batch_op.drop_column("is_verified")
