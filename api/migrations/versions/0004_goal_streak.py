"""daily goal, streak history, streak reminder

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-15 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "app_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("daily_goal", sa.Integer(), server_default="20", nullable=False),
        sa.Column("timezone", sa.String(length=64), server_default="UTC", nullable=False),
        sa.Column("streak_reminder_hour", sa.Integer(), server_default="21", nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("id = 1", name="single_row"),
        sa.CheckConstraint("daily_goal BETWEEN 1 AND 500", name="goal_range"),
        sa.CheckConstraint("streak_reminder_hour BETWEEN 0 AND 23", name="streak_hour_range"),
    )
    op.create_table(
        "daily_activity",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("exercises_done", sa.Integer(), server_default="0", nullable=False),
        # The goal in force on that day, so changing it later never rewrites history.
        sa.Column("goal", sa.Integer(), nullable=False),
        sa.Column("goal_met", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.PrimaryKeyConstraint("day"),
    )
    op.add_column("push_subscriptions", sa.Column("last_streak_sent_on", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("push_subscriptions", "last_streak_sent_on")
    op.drop_table("daily_activity")
    op.drop_table("app_settings")
