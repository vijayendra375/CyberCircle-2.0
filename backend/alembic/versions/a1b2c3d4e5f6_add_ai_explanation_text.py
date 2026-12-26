"""add ai_explanation_text to risk_assessments

Feature 25 (D-026): the AI explanation is cached in a SEPARATE column so the
deterministic explanation of record (explanation_text) is never overwritten.
Additive and reversible; no existing column or row is modified or destroyed.

Revision ID: a1b2c3d4e5f6
Revises: d172a79bf6a0
Create Date: 2026-12-20
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: str | None = 'd172a79bf6a0'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        'risk_assessments',
        sa.Column('ai_explanation_text', sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('risk_assessments', 'ai_explanation_text')