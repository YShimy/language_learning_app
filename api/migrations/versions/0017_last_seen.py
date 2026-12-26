"""users.last_seen_at, for the admin screen

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-26 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("last_seen_at", sa.DateTime(timezone=True)))
    # Sessions that exist already say when their user was last here.
    op.execute(
        "UPDATE users u SET last_seen_at ="
        " (SELECT max(last_used_at) FROM user_sessions s WHERE s.user_id = u.id)"
    )


def downgrade() -> None:
    op.drop_column("users", "last_seen_at")
