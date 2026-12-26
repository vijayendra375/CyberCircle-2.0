"""add email verification fields to users

Phase 2: email ownership verification. Adds is_verified plus a
single-use, time-bound verification token (hash + expiry) to the users
table. Additive and reversible: no existing column or row is modified or
destroyed. Seeded demo accounts remain verified.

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
        batch_op.add_column(
            sa.Column("is_verified", sa.Boolean(), nullable=False)
        )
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
