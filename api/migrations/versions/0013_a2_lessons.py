"""course: the content of the A2 lessons (36-74)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-24 17:00:00

Fills the plan of 0011: grammar chapters, grammar practice, new words, missions
and listening dialogues. Words are only staged (``unit_words``), so nothing
becomes a due review until the learner learns the lesson.
"""

import json
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, insert

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Checked against the app's schemas by tests/test_a2_lessons.py.
SEED = Path(__file__).resolve().parents[1] / "data" / "0013_a2_lessons.json"

units = sa.table(
    "units", sa.column("id"), sa.column("position"), sa.column("kind"),
    sa.column("learned_at"), sa.column("chapter_slug"),
)  # fmt: skip
unit_words = sa.table("unit_words", sa.column("unit_id"), sa.column("payload", JSONB))
chapters = sa.table(
    "grammar_chapters", sa.column("slug"), sa.column("lesson"), sa.column("title"),
    sa.column("summary"), sa.column("when_to_use"), sa.column("blocks", JSONB),
)  # fmt: skip
topics = sa.table(
    "drill_topics", sa.column("id", sa.Integer), sa.column("slug"), sa.column("lesson"),
    sa.column("chapter_slug"), sa.column("title"), sa.column("summary"),
    sa.column("blocks", JSONB),
)  # fmt: skip
drills = sa.table(
    "drills", sa.column("topic_id"), sa.column("position"), sa.column("content", JSONB)
)


def _talk_table(name: str) -> sa.TableClause:
    return sa.table(
        name, sa.column("slug"), sa.column("lesson"), sa.column("title"),
        sa.column("content", JSONB),
    )  # fmt: skip


TALK = {"mission": _talk_table("missions"), "dialogue": _talk_table("dialogues")}


def seed(conn: sa.Connection, lessons: list[dict]) -> None:
    """Add the lessons. One that was already prepared through the connector, or
    learned, is left alone; so is any existing row with the same slug."""
    for lesson in lessons:
        unit = conn.execute(
            sa.select(units.c.id, units.c.learned_at).where(units.c.position == lesson["lesson"])
        ).one()
        prepared = conn.execute(
            sa.select(sa.exists().where(unit_words.c.unit_id == unit.id))
        ).scalar_one()
        if unit.learned_at is not None or prepared:
            continue

        if chapter := lesson.get("chapter"):
            conn.execute(insert(chapters).values(**chapter).on_conflict_do_nothing())
            conn.execute(
                units.update().where(units.c.id == unit.id).values(chapter_slug=chapter["slug"])
            )
        if practice := lesson.get("practice"):
            row = {k: practice[k] for k in ("slug", "lesson", "title", "summary", "blocks")}
            topic_id = conn.execute(
                insert(topics)
                .values(**row, chapter_slug=practice["chapter"])
                .on_conflict_do_nothing()
                .returning(topics.c.id)
            ).scalar_one_or_none()
            if topic_id is not None:
                conn.execute(
                    drills.insert(),
                    [
                        {"topic_id": topic_id, "position": n, "content": d}
                        for n, d in enumerate(practice["drills"], start=1)
                    ],
                )
        if words := lesson.get("words"):
            conn.execute(unit_words.insert(), [{"unit_id": unit.id, "payload": w} for w in words])
        for kind, table in TALK.items():
            row = lesson[kind]
            content = {k: v for k, v in row.items() if k not in ("slug", "lesson", "title")}
            conn.execute(
                insert(table)
                .values(slug=row["slug"], lesson=row["lesson"], title=row["title"], content=content)
                .on_conflict_do_nothing()
            )


def upgrade() -> None:
    seed(op.get_bind(), json.loads(SEED.read_text(encoding="utf-8")))


def downgrade() -> None:
    """Remove the seeded content. Words of lessons already learned stay in ``words``."""
    conn = op.get_bind()
    lessons = json.loads(SEED.read_text(encoding="utf-8"))

    def slugs(kind: str) -> list[str]:
        return [lesson[kind]["slug"] for lesson in lessons if lesson.get(kind)]

    seeded_units = sa.select(units.c.id).where(units.c.chapter_slug.in_(slugs("chapter")))
    conn.execute(unit_words.delete().where(unit_words.c.unit_id.in_(seeded_units)))
    conn.execute(
        units.update().where(units.c.chapter_slug.in_(slugs("chapter"))).values(chapter_slug=None)
    )
    conn.execute(chapters.delete().where(chapters.c.slug.in_(slugs("chapter"))))
    conn.execute(topics.delete().where(topics.c.slug.in_(slugs("practice"))))  # drills cascade
    for kind, table in TALK.items():
        conn.execute(table.delete().where(table.c.slug.in_(slugs(kind))))
