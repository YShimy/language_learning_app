"""exercise fields: word pos, translated example, cloze; review_log outcome

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-15 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("words", sa.Column("pos", sa.String(length=16), nullable=True))
    op.add_column("words", sa.Column("example_translation", sa.Text(), nullable=True))
    # The exact form in `example` to blank out for a fill-in exercise (fährt, not fahren).
    op.add_column("words", sa.Column("cloze", sa.String(length=200), nullable=True))
    op.create_check_constraint(
        "pos_valid",
        "words",
        "pos IN ('noun', 'verb', 'adj', 'adv', 'pron', 'num', 'phrase', 'other')",
    )
    op.add_column("review_log", sa.Column("exercise_type", sa.String(length=24), nullable=True))
    op.add_column("review_log", sa.Column("outcome", sa.String(length=8), nullable=True))
    op.create_check_constraint(
        "outcome_valid", "review_log", "outcome IN ('correct', 'near', 'wrong')"
    )


def downgrade() -> None:
    op.drop_constraint("outcome_valid", "review_log", type_="check")
    op.drop_column("review_log", "outcome")
    op.drop_column("review_log", "exercise_type")
    op.drop_constraint("pos_valid", "words", type_="check")
    op.drop_column("words", "cloze")
    op.drop_column("words", "example_translation")
    op.drop_column("words", "pos")
