"""natural voice: a cache of synthesised clips

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-25 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tts_clips",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("voice", sa.String(length=80), nullable=False),
        sa.Column("rate", sa.Float(), nullable=False),
        sa.Column("rate_applied", sa.Boolean(), nullable=False),
        sa.Column("chars", sa.Integer(), nullable=False),
        sa.Column("audio", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index("ix_tts_clips_created_at", "tts_clips", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_tts_clips_created_at", table_name="tts_clips")
    op.drop_table("tts_clips")
