"""add email verification fields to users

Phase 2: email ownership verification. Existing users receive an explicit
unverified state during the additive migration; new registrations also
start unverified. A temporary server default makes the NOT NULL column safe
for populated PostgreSQL tables, then is removed so future writes are governed
by the application/model rather than a permanent database default.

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
    with op.batch_alter_table("users", schema=None) as batch_op:
        # PostgreSQL requires a value for existing rows when adding a NOT NULL
        # column. The temporary default backfills those rows as unverified.
        batch_op.add_column(
            sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false())
        )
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
