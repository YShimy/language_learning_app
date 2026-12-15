"""grammar chapters and mistake-to-chapter links

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-15 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "grammar_chapters",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        # Course lesson number, matched against "Lesson N: ..." topics. Null for
        # a chapter that is not tied to one lesson.
        sa.Column("lesson", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("when_to_use", sa.Text(), nullable=False),
        # Typed blocks (decision, rule, table, cue, example), validated on save.
        sa.Column("blocks", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_grammar_chapters_lesson", "grammar_chapters", ["lesson"])
    op.add_column("mistakes", sa.Column("chapter_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "mistakes_chapter_id_fkey",
        "mistakes",
        "grammar_chapters",
        ["chapter_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("mistakes_chapter_id_fkey", "mistakes", type_="foreignkey")
    op.drop_column("mistakes", "chapter_id")
    op.drop_index("ix_grammar_chapters_lesson", table_name="grammar_chapters")
    op.drop_table("grammar_chapters")
