"""conversation practice: missions, listening dialogues, say-it-aloud answers

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-23 16:00:00
"""

import json
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Checked against the MissionIn and DialogueIn schemas by tests/test_talk.py.
SEED = Path(__file__).resolve().parents[1] / "data" / "0012_a1_conversation.json"


def _content_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("lesson", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("times_done", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_done_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    missions = op.create_table(
        "missions",
        *_content_columns(),
        sa.Column("goals_reached", sa.Integer(), nullable=True),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_missions_lesson", "missions", ["lesson"])
    dialogues = op.create_table(
        "dialogues",
        *_content_columns(),
        sa.Column("last_correct", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_dialogues_lesson", "dialogues", ["lesson"])
    op.create_table(
        "aloud_answers",
        sa.Column("item_kind", sa.String(length=10), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.String(length=8), nullable=False),
        sa.Column("streak", sa.Integer(), server_default="0", nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("item_kind IN ('word', 'drill')", name="aloud_kind_valid"),
        sa.CheckConstraint("rating IN ('said', 'almost', 'missed')", name="aloud_rating_valid"),
        sa.PrimaryKeyConstraint("item_kind", "item_id"),
    )

    seed = json.loads(SEED.read_text(encoding="utf-8"))
    conn = op.get_bind()
    for table, rows in ((missions, seed["missions"]), (dialogues, seed["dialogues"])):
        conn.execute(
            table.insert(),
            [
                {
                    "slug": r["slug"],
                    "lesson": r["lesson"],
                    "title": r["title"],
                    "content": {k: v for k, v in r.items() if k not in ("slug", "lesson", "title")},
                }
                for r in rows
            ],
        )


def downgrade() -> None:
    op.drop_table("aloud_answers")
    op.drop_table("dialogues")
    op.drop_table("missions")
