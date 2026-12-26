"""accounts: give every learner's data an owner

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-26 12:00:00

Until now the app had one user, so personal state sat in the same rows as the
shared course. This splits them:

- ``users``, with one row: the owner, who gets all existing progress. The owner
  has no password until they set one in the app; nothing secret is in this file.
- a ``user_id`` on the tables that were already personal (words, mistakes, ...);
- new per-user tables for state that sat on shared rows (units, drills,
  missions, dialogues).

It also stages the words of lessons 1-23, which were taught in Claude chats and
only ever existed in the owner's own vocabulary, so that a new user can learn them.

Everything it changes is first copied to the schema ``backup_0014``, in the same
transaction. Drop that schema by hand once the new version has proved itself.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BACKUP = "backup_0014"
BACKED_UP = (
    "words", "mistakes", "review_log", "push_subscriptions", "app_settings", "daily_activity",
    "aloud_answers", "units", "unit_words", "drills", "missions", "dialogues",
)  # fmt: skip
OWNER = "(SELECT id FROM users ORDER BY id LIMIT 1)"
SRS = "ease, interval_days, repetitions, due_at, created_at"


def _user_fk(name: str = "user_id", **kw) -> sa.Column:
    return sa.Column(
        name, sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, **kw
    )


def _srs_columns() -> list[sa.Column]:
    now = sa.text("now()")
    return [
        sa.Column("ease", sa.Float(), server_default="2.5", nullable=False),
        sa.Column("interval_days", sa.Integer(), server_default="0", nullable=False),
        sa.Column("repetitions", sa.Integer(), server_default="0", nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
    ]


def _talk_progress(name: str, content: str, *extra: sa.Column) -> None:
    key = f"{content}_id"
    op.create_table(
        name,
        _user_fk(),
        sa.Column(
            key,
            sa.Integer(),
            sa.ForeignKey(f"{content}s.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("times_done", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_done_at", sa.DateTime(timezone=True), nullable=True),
        *extra,
        sa.PrimaryKeyConstraint("user_id", key),
    )
    op.create_index(f"ix_{name}_{key}", name, [key])


def _add_owner(table: str) -> None:
    """Add user_id, give every existing row to the owner, then require it."""
    op.add_column(table, sa.Column("user_id", sa.Integer(), nullable=True))
    op.execute(f"UPDATE {table} SET user_id = {OWNER}")
    op.alter_column(table, "user_id", nullable=False)
    op.create_foreign_key(
        f"{table}_user_id_fkey", table, "users", ["user_id"], ["id"], ondelete="CASCADE"
    )


def _back_up() -> None:
    op.execute(f"DROP SCHEMA IF EXISTS {BACKUP} CASCADE")
    op.execute(f"CREATE SCHEMA {BACKUP}")
    for table in BACKED_UP:
        op.execute(f"CREATE TABLE {BACKUP}.{table} AS TABLE public.{table}")


def upgrade() -> None:
    _back_up()

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=32), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("is_admin", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_users_username_lower", "users", [sa.text("lower(username)")], unique=True)
    op.execute("INSERT INTO users (username, is_admin) VALUES ('owner', true)")

    # Tables that were already personal.
    for table in ("words", "mistakes", "review_log", "push_subscriptions", "daily_activity",
                  "aloud_answers"):  # fmt: skip
        _add_owner(table)

    op.drop_constraint("words_language_code_article_lemma_key", "words", type_="unique")
    op.create_unique_constraint(
        "words_user_id_language_code_article_lemma_key",
        "words",
        ["user_id", "language_code", "article", "lemma"],
        postgresql_nulls_not_distinct=True,
    )
    op.drop_constraint("mistakes_language_code_wrong_correct_key", "mistakes", type_="unique")
    op.create_unique_constraint(
        "mistakes_user_id_language_code_wrong_correct_key",
        "mistakes",
        ["user_id", "language_code", "wrong", "correct"],
    )
    op.create_index("ix_review_log_user_reviewed", "review_log", ["user_id", "reviewed_at"])
    op.create_index("ix_push_subscriptions_user_id", "push_subscriptions", ["user_id"])
    op.drop_constraint("daily_activity_pkey", "daily_activity", type_="primary")
    op.create_primary_key("daily_activity_pkey", "daily_activity", ["user_id", "day"])
    op.drop_constraint("aloud_answers_pkey", "aloud_answers", type_="primary")
    op.create_primary_key(
        "aloud_answers_pkey", "aloud_answers", ["user_id", "item_kind", "item_id"]
    )

    # Settings: the single row's id becomes its user.
    op.drop_constraint("single_row", "app_settings", type_="check")
    op.alter_column("app_settings", "id", new_column_name="user_id", server_default=None)
    op.execute(f"UPDATE app_settings SET user_id = {OWNER}")
    op.create_foreign_key(
        "app_settings_user_id_fkey", "app_settings", "users", ["user_id"], ["id"],
        ondelete="CASCADE",
    )  # fmt: skip

    # State that sat on shared rows.
    op.create_table(
        "unit_progress",
        _user_fk(),
        sa.Column(
            "unit_id", sa.Integer(), sa.ForeignKey("units.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("learned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("learned_via", sa.String(length=16), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "unit_id"),
        sa.CheckConstraint("learned_via IN ('app', 'claude')", name="learned_via_valid"),
    )
    op.create_index("ix_unit_progress_unit_id", "unit_progress", ["unit_id"])
    op.execute(
        "INSERT INTO unit_progress (user_id, unit_id, learned_at, learned_via)"
        f" SELECT {OWNER}, id, learned_at, coalesce(learned_via, 'app') FROM units"
        " WHERE learned_at IS NOT NULL"
    )
    op.drop_constraint("learned_via_valid", "units", type_="check")
    op.drop_column("units", "learned_at")
    op.drop_column("units", "learned_via")

    op.create_table(
        "drill_progress",
        _user_fk(),
        sa.Column(
            "drill_id", sa.Integer(), sa.ForeignKey("drills.id", ondelete="CASCADE"), nullable=False
        ),
        *_srs_columns(),
        sa.PrimaryKeyConstraint("user_id", "drill_id"),
    )
    op.create_index("ix_drill_progress_drill_id", "drill_progress", ["drill_id"])
    op.create_index("ix_drill_progress_due_at", "drill_progress", ["due_at"])
    # Any answer, right or wrong, sets an interval: 0 means never asked.
    op.execute(
        f"INSERT INTO drill_progress (user_id, drill_id, {SRS})"
        f" SELECT {OWNER}, id, {SRS} FROM drills WHERE interval_days > 0"
    )
    op.drop_index("ix_drills_due_at", table_name="drills")
    for column in SRS.split(", "):
        op.drop_column("drills", column)

    _talk_progress(
        "mission_progress",
        "mission",
        sa.Column("goals_reached", sa.Integer(), nullable=True),
        sa.Column("feedback", sa.Text(), nullable=True),
    )
    _talk_progress(
        "dialogue_progress", "dialogue", sa.Column("last_correct", sa.Integer(), nullable=True)
    )
    for content, extra in (("mission", "goals_reached, feedback"), ("dialogue", "last_correct")):
        columns = f"times_done, last_done_at, {extra}"
        op.execute(
            f"INSERT INTO {content}_progress (user_id, {content}_id, {columns})"
            f" SELECT {OWNER}, id, {columns} FROM {content}s WHERE times_done > 0"
        )
        for column in columns.split(", "):
            op.drop_column(f"{content}s", column)

    # Lessons taught in Claude chats: stage the owner's words for everyone else.
    op.execute(
        """
        INSERT INTO unit_words (unit_id, payload)
        SELECT u.id, jsonb_strip_nulls(jsonb_build_object(
            'article', w.article, 'lemma', w.lemma, 'plural', w.plural,
            'translation', w.translation, 'example', w.example,
            'example_translation', w.example_translation, 'cloze', w.cloze, 'pos', w.pos))
        FROM units u
        JOIN words w ON w.topic LIKE 'Lesson ' || u.position || ':%'
        WHERE u.kind = 'lesson'
          AND NOT EXISTS (SELECT 1 FROM unit_words x WHERE x.unit_id = u.id)
        ORDER BY u.position, w.id
        """
    )


def downgrade() -> None:
    """Back to one user: the owner's progress returns to the shared rows. Other
    users' progress is deleted, because the old schema has no place for it."""
    for table in ("words", "mistakes", "review_log", "push_subscriptions", "daily_activity",
                  "aloud_answers", "app_settings", "unit_progress", "drill_progress",
                  "mission_progress", "dialogue_progress"):  # fmt: skip
        op.execute(f"DELETE FROM {table} WHERE user_id <> {OWNER}")

    for content, extra in (
        ("mission", [sa.Column("goals_reached", sa.Integer()), sa.Column("feedback", sa.Text())]),
        ("dialogue", [sa.Column("last_correct", sa.Integer())]),
    ):
        columns = [
            sa.Column("times_done", sa.Integer(), server_default="0", nullable=False),
            sa.Column("last_done_at", sa.DateTime(timezone=True)),
            *extra,
        ]
        for column in columns:
            op.add_column(f"{content}s", column)
        assignments = ", ".join(f"{c.name} = p.{c.name}" for c in columns)
        op.execute(
            f"UPDATE {content}s c SET {assignments} FROM {content}_progress p"
            f" WHERE p.{content}_id = c.id"
        )
        op.drop_table(f"{content}_progress")

    for column in _srs_columns():
        op.add_column("drills", column)
    op.create_index("ix_drills_due_at", "drills", ["due_at"])
    assignments = ", ".join(f"{c} = p.{c}" for c in SRS.split(", "))
    op.execute(f"UPDATE drills d SET {assignments} FROM drill_progress p WHERE p.drill_id = d.id")
    op.drop_table("drill_progress")

    op.add_column("units", sa.Column("learned_at", sa.DateTime(timezone=True)))
    op.add_column("units", sa.Column("learned_via", sa.String(length=16)))
    op.create_check_constraint("learned_via_valid", "units", "learned_via IN ('app', 'claude')")
    op.execute(
        "UPDATE units u SET learned_at = p.learned_at, learned_via = p.learned_via"
        " FROM unit_progress p WHERE p.unit_id = u.id"
    )
    op.drop_table("unit_progress")
    # The staged words of lessons 1-23 stay: a learned lesson ignores them.

    op.drop_constraint("app_settings_user_id_fkey", "app_settings", type_="foreignkey")
    op.execute("UPDATE app_settings SET user_id = 1")
    op.alter_column("app_settings", "user_id", new_column_name="id")
    op.create_check_constraint("single_row", "app_settings", "id = 1")

    op.drop_constraint("aloud_answers_pkey", "aloud_answers", type_="primary")
    op.drop_constraint("daily_activity_pkey", "daily_activity", type_="primary")
    # Dropping user_id takes its indexes, foreign key and unique constraints along.
    for table in ("words", "mistakes", "review_log", "push_subscriptions", "daily_activity",
                  "aloud_answers"):  # fmt: skip
        op.drop_column(table, "user_id")
    op.create_primary_key("aloud_answers_pkey", "aloud_answers", ["item_kind", "item_id"])
    op.create_primary_key("daily_activity_pkey", "daily_activity", ["day"])
    op.create_unique_constraint(
        "words_language_code_article_lemma_key",
        "words",
        ["language_code", "article", "lemma"],
        postgresql_nulls_not_distinct=True,
    )
    op.create_unique_constraint(
        "mistakes_language_code_wrong_correct_key",
        "mistakes",
        ["language_code", "wrong", "correct"],
    )
    op.drop_table("users")
