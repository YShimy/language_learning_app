"""course units staged for learning in the app

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-15 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A unit is a lesson's worth of NEW words, staged here. They only enter
    # `words` (and so reviews, stats, reminders) when the learner learns the
    # unit, so nothing that reads `words` needs to know about unlearned material.
    op.create_table(
        "units",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("chapter_slug", sa.String(length=80), nullable=True),
        sa.Column("learned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("learned_via", sa.String(length=16), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("position"),
        sa.CheckConstraint("learned_via IN ('app', 'claude')", name="learned_via_valid"),
    )
    op.create_table(
        "unit_words",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("unit_id", sa.Integer(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["unit_id"], ["units.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_unit_words_unit_id", "unit_words", ["unit_id"])


def downgrade() -> None:
    op.drop_index("ix_unit_words_unit_id", table_name="unit_words")
    op.drop_table("unit_words")
    op.drop_table("units")
