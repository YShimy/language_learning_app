"""Migration 0015 moves the one user's data to the owner account. Nothing may be
lost or change on the way there, or on the way back."""

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.db import get_engine
from app.schemas import WordIn
from tests.conftest import HERE

CFG = Config(f"{HERE}/../alembic.ini")

SEED = """
TRUNCATE words, mistakes, review_log, push_subscriptions, app_settings, daily_activity,
    aloud_answers RESTART IDENTITY;
INSERT INTO words (language_code, article, lemma, translation, topic, example, cloze, starred,
                   ease, interval_days, repetitions, due_at) VALUES
    ('de', 'der', 'Hund', 'dog', 'Lesson 6: der / die / das', 'Der Hund ist da.', 'Hund', true,
     2.1, 9, 3, '2027-01-03'),
    ('de', NULL, 'hallo', 'hello', 'Lesson 1: Greetings', NULL, NULL, false,
     2.5, 0, 0, '2026-12-01'),
    ('de', NULL, 'privat', 'private', NULL, NULL, NULL, false, 2.5, 1, 1, '2026-12-02');
INSERT INTO mistakes (language_code, wrong, correct, times_seen) VALUES ('de', 'x', 'y', 4);
INSERT INTO review_log (item_kind, item_id, grade, interval_before, interval_after)
    VALUES ('word', 1, 5, 3, 9), ('drill', 5, 1, 0, 1);
INSERT INTO push_subscriptions (endpoint, p256dh, auth, timezone, reminder_hour)
    VALUES ('https://push.example/1', 'k', 'a', 'Africa/Cairo', 19);
INSERT INTO app_settings (id, daily_goal, timezone, streak_reminder_hour)
    VALUES (1, 25, 'Africa/Cairo', 22);
INSERT INTO daily_activity (day, exercises_done, goal, goal_met) VALUES
    ('2026-12-24', 30, 25, true), ('2026-12-25', 26, 25, true);
INSERT INTO aloud_answers (item_kind, item_id, rating, streak, answered_at)
    VALUES ('word', 1, 'said', 2, '2026-12-25');
UPDATE drills SET ease = 1.9, interval_days = 1, repetitions = 0, due_at = '2026-12-26'
    WHERE id = 5;
UPDATE missions SET times_done = 2, last_done_at = '2026-12-25', goals_reached = 3, feedback = 'Gut'
    WHERE id = 1;
UPDATE dialogues SET times_done = 1, last_done_at = '2026-12-25', last_correct = 2 WHERE id = 1;
UPDATE units SET learned_at = '2026-12-20', learned_via = 'app' WHERE position = 24;
"""
OLD_TABLES = (
    "words", "mistakes", "review_log", "push_subscriptions", "app_settings", "daily_activity",
    "aloud_answers", "units", "drills", "missions", "dialogues",
)  # fmt: skip


def rows(conn, sql: str) -> list[dict]:
    return [dict(r._mapping) for r in conn.execute(text(sql))]


def same(a: list[dict], b: list[dict], ignore: tuple[str, ...] = ()) -> bool:
    """Equal as sets of rows, whatever the order of rows and columns."""

    def norm(rs):
        return sorted(sorted((k, str(v)) for k, v in r.items() if k not in ignore) for r in rs)

    return norm(a) == norm(b)


def dump(conn) -> dict[str, list]:
    return {t: rows(conn, f"SELECT * FROM {t}") for t in OLD_TABLES}


@pytest.fixture
def at_0014():
    """The database as it was with one user, holding some of everything."""
    command.downgrade(CFG, "base")
    command.upgrade(CFG, "0014")
    with get_engine().begin() as conn:
        for statement in SEED.split(";\n"):
            if statement.strip():
                conn.execute(text(statement))
        before = dump(conn)
    yield before
    command.upgrade(CFG, "head")
    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE units, drill_topics RESTART IDENTITY CASCADE"))


def test_the_owner_keeps_everything(at_0014):
    command.upgrade(CFG, "0015")
    with get_engine().connect() as conn:
        (owner,) = rows(conn, "SELECT * FROM users")
        assert owner["is_admin"] and owner["password_hash"] is None

        for table in ("words", "mistakes", "review_log", "push_subscriptions", "daily_activity",
                      "aloud_answers"):  # fmt: skip
            now = rows(conn, f"SELECT * FROM {table}")
            assert {r.pop("user_id") for r in now} == {owner["id"]}, table
            assert same(now, at_0014[table]), table

        assert rows(conn, "SELECT user_id, daily_goal, timezone FROM app_settings") == [
            {"user_id": owner["id"], "daily_goal": 25, "timezone": "Africa/Cairo"}
        ]
        learned = rows(conn, "SELECT unit_id AS id, learned_at, learned_via FROM unit_progress")
        before = [
            {k: u[k] for k in ("id", "learned_at", "learned_via")}
            for u in at_0014["units"]
            if u["learned_at"]
        ]
        assert same(learned, before) and len(learned) == 24
        assert rows(
            conn, "SELECT drill_id, ease, interval_days, repetitions FROM drill_progress"
        ) == [{"drill_id": 5, "ease": 1.9, "interval_days": 1, "repetitions": 0}]
        (mission,) = rows(conn, "SELECT * FROM mission_progress")
        assert (mission["times_done"], mission["goals_reached"], mission["feedback"]) == (
            2, 3, "Gut",
        )  # fmt: skip
        (dialogue,) = rows(conn, "SELECT * FROM dialogue_progress")
        assert (dialogue["times_done"], dialogue["last_correct"]) == (1, 2)

        # The copy taken before anything was touched is complete.
        for table in OLD_TABLES:
            assert same(rows(conn, f"SELECT * FROM backup_0014.{table}"), at_0014[table]), table


def test_words_taught_in_chats_become_lesson_content(at_0014):
    command.upgrade(CFG, "0015")
    with get_engine().connect() as conn:
        staged = rows(
            conn,
            "SELECT u.position, w.payload FROM unit_words w JOIN units u ON u.id = w.unit_id"
            " WHERE u.position < 24 ORDER BY u.position",
        )
    assert [s["position"] for s in staged] == [1, 6]  # "privat" belongs to no lesson
    hund = staged[1]["payload"]
    assert hund == {
        "article": "der", "lemma": "Hund", "translation": "dog", "example": "Der Hund ist da.",
        "cloze": "Hund",
    }  # fmt: skip
    assert all(WordIn.model_validate(s["payload"]) for s in staged)


def test_downgrade_restores_the_single_user(at_0014):
    command.upgrade(CFG, "0015")
    with get_engine().begin() as conn:
        # A second user's progress has no place in the old schema and is dropped.
        conn.execute(text("INSERT INTO users (id, username) VALUES (7, 'anna')"))
        conn.execute(
            text(
                "INSERT INTO words (user_id, language_code, lemma, translation)"
                " VALUES (7, 'de', 'hallo', 'hi')"
            )
        )
    command.downgrade(CFG, "0014")
    with get_engine().connect() as conn:
        after = dump(conn)
    for table in OLD_TABLES:
        # Exercises never answered get a fresh date: it means nothing for them.
        ignore = ("due_at", "created_at") if table == "drills" else ()
        assert same(after[table], at_0014[table], ignore), table
