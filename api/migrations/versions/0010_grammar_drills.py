"""grammar practice: topics and drills, seeded with A1

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23 14:00:00
"""

import json
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Checked against the DrillTopicIn schema by tests/test_drills.py.
SEED = Path(__file__).resolve().parents[1] / "data" / "0010_a1_grammar_drills.json"


def upgrade() -> None:
    topics = op.create_table(
        "drill_topics",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("lesson", sa.Integer(), nullable=True),
        sa.Column("chapter_slug", sa.String(length=80), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("blocks", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug"),
    )
    op.create_index("ix_drill_topics_lesson", "drill_topics", ["lesson"])
    drills = op.create_table(
        "drills",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("ease", sa.Float(), server_default="2.5", nullable=False),
        sa.Column("interval_days", sa.Integer(), server_default="0", nullable=False),
        sa.Column("repetitions", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "due_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["topic_id"], ["drill_topics.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_drills_topic_id", "drills", ["topic_id"])
    op.create_index("ix_drills_due_at", "drills", ["due_at"])

    op.drop_constraint("item_kind_valid", "review_log", type_="check")
    op.create_check_constraint(
        "item_kind_valid", "review_log", "item_kind IN ('word', 'mistake', 'drill')"
    )

    conn = op.get_bind()
    for t in json.loads(SEED.read_text(encoding="utf-8")):
        topic_id = conn.execute(
            topics.insert()
            .values(
                slug=t["slug"],
                lesson=t["lesson"],
                chapter_slug=t["chapter"],
                title=t["title"],
                summary=t["summary"],
                blocks=t["blocks"],
            )
            .returning(topics.c.id)
        ).scalar_one()
        conn.execute(
            drills.insert(),
            [
                {"topic_id": topic_id, "position": n, "content": d}
                for n, d in enumerate(t["drills"], start=1)
            ],
        )


def downgrade() -> None:
    op.execute("DELETE FROM review_log WHERE item_kind = 'drill'")
    op.drop_constraint("item_kind_valid", "review_log", type_="check")
    op.create_check_constraint("item_kind_valid", "review_log", "item_kind IN ('word', 'mistake')")
    op.drop_table("drills")
    op.drop_table("drill_topics")
