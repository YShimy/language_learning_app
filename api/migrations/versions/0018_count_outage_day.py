"""Count 2026-12-29 as a met day for the owner, who couldn't reach the app

The number of answers stays as it was; only the goal counts as met, so the
streak goes on. See docs/adr/0004-second-web-host.md.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-30 11:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OWNERS_DAY = "day = DATE '2026-12-29' AND user_id IN (SELECT id FROM users WHERE is_admin)"


def upgrade() -> None:
    op.execute(f"UPDATE daily_activity SET goal_met = true WHERE {OWNERS_DAY}")


def downgrade() -> None:
    op.execute(f"UPDATE daily_activity SET goal_met = exercises_done >= goal WHERE {OWNERS_DAY}")
