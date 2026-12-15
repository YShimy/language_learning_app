"""course syllabus: levels, units and lesson plans on the units table

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-16 10:00:00

A `units` row is one lesson (position = lesson number). This adds the course
plan to it and seeds the learner's own course outline (Pre-A1 to A1.2, lessons
1-35, as given by the Deutsch chat). Lessons 1-23 were taught in the chat, so
they start as learned via Claude.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UNITS = {
    1: ("PRE-A1", "Pre-A1 Foundations"),
    2: ("A1.1", "A1.1 Everyday Basics"),
    3: ("A1.2", "A1.2 Real-World Situations"),
    4: ("A1.2", "Final A1 Assessment"),
}

# (lesson, unit, title, grammar, goals, kind, review_from, review_to)
LESSONS = [
    (1, 1, "Greetings & Introductions", None,
     "greet people at any time of day, introduce myself, ask a name, say goodbye formally and informally", "lesson", None, None),
    (2, 1, "Numbers 0–20", None, "count 0–20, say my age and how many of something I have", "lesson", None, None),
    (3, 1, "Numbers 21–100", "compound numbers (ones + und + tens)",
     "build any number from 21 to 100 and use it for prices and ages", "lesson", None, None),
    (4, 1, "Personal Pronouns & sein (to be)", "personal pronouns, sein conjugation, du vs Sie",
     "describe myself and others with \"to be\" sentences and tell informal and formal \"you\" apart", "lesson", None, None),
    (5, 1, "The Verb haben (to have)", "haben conjugation",
     "say what I and others have and ask \"Hast du …?\"", "lesson", None, None),
    (6, 1, "Definite Articles: der / die / das", "noun gender, definite articles",
     "use the right article for common nouns and build \"the … is …\" sentences", "lesson", None, None),
    (7, 1, "Indefinite Articles: ein / eine, and kein", "indefinite articles, kein/keine",
     "say \"a/an\" with the right gender and negate a noun with kein", "lesson", None, None),
    (8, 1, "Plural Forms of Nouns", "plural patterns (-e, -er, -(e)n, -s, umlaut), die for all plurals",
     "form common plurals and talk about more than one of something", "lesson", None, None),
    (9, 1, "Checkpoint 1 — Foundations Review", None,
     "prove readiness for A1.1 across greetings, numbers, sein, haben, articles and plurals", "checkpoint", 1, 8),
    (10, 2, "Present Tense: Regular Verbs", "present tense endings of regular verbs",
     "conjugate any regular verb and build subject + verb + object sentences", "lesson", None, None),
    (11, 2, "Present Tense: Stem-Changing Verbs", "a→ä, e→i, e→ie stem changes",
     "talk about eating, speaking, seeing, driving and reading with the right du/er forms", "lesson", None, None),
    (12, 2, "W-Questions", "W-words, verb-second word order",
     "ask open questions (who, what, where, when, why, how, where from)", "lesson", None, None),
    (13, 2, "Yes/No Questions & Word Order", "verb-first questions, ja/nein/doch",
     "turn any statement into a yes/no question and contradict a negative question with doch", "lesson", None, None),
    (14, 2, "Negation: nicht vs kein", "nicht vs kein, position of nicht",
     "negate nouns, verbs and adjectives correctly", "lesson", None, None),
    (15, 2, "The Accusative Case", "accusative articles and pronouns",
     "use den/einen/keinen and mich/dich/ihn/uns for direct objects", "lesson", None, None),
    (16, 2, "möchten & mögen", "möchten vs mögen", "order politely and say what I like", "lesson", None, None),
    (17, 2, "Family Members & Possessive Pronouns", "possessive pronouns (mein, dein, sein, ihr …)",
     "introduce my family and someone else's", "lesson", None, None),
    (18, 2, "Days, Months & Dates", "am + day, im + month",
     "name days and months, say today's date and my birthday", "lesson", None, None),
    (19, 2, "Telling Time", "um + clock time, halb",
     "ask and tell the time and say when something happens", "lesson", None, None),
    (20, 2, "Basic Adjectives", "adjectives after sein (no endings)",
     "describe people and things with common adjectives and their opposites", "lesson", None, None),
    (21, 2, "Checkpoint 2 — A1.1 Review", None,
     "prove readiness for A1.2 across verbs, questions, negation, accusative, possessives, time and adjectives", "checkpoint", 10, 20),
    (22, 3, "Modal Verbs I: können & müssen", "modal verbs, verb bracket",
     "say what I can and have to do, and tell \"muss nicht\" apart from \"must not\"", "lesson", None, None),
    (23, 3, "Modal Verbs II: dürfen, wollen & sollen", "dürfen, wollen, sollen, man",
     "ask permission, state rules, talk about plans and pass on instructions", "lesson", None, None),
    (24, 3, "The Dative Case (and prepositions with a fixed case)",
     "dative articles and pronouns, dative verbs, dative and accusative prepositions",
     "talk about giving, helping and belonging, and pick the right case after fixed-case prepositions", "lesson", None, None),
    (25, 3, "Prepositions of Place: Wo? vs Wohin?", "two-way prepositions, liegen/legen, stehen/stellen",
     "describe where things are and where they go", "lesson", None, None),
    (26, 3, "Food, Drink & Ordering in a Café", "ich hätte gern / ich nehme, schmecken + dative",
     "order food and drinks, understand the waiter and pay the bill", "lesson", None, None),
    (27, 3, "Shopping, Prices & Clothes", "ihn/sie/es replacing nouns, passen/gefallen/stehen + dative",
     "ask about prices, find clothes in my size and pay", "lesson", None, None),
    (28, 3, "Places, Directions & Getting Around", "es gibt, nach/zu/in for destinations, mit + dative",
     "ask for and follow directions and say how I travel", "lesson", None, None),
    (29, 3, "Weather, Seasons & Dates", "impersonal es, ordinal numbers, um/am/im",
     "talk about the weather and seasons and say full dates and years", "lesson", None, None),
    (30, 3, "Hobbies, Free Time & Verb-Second Word Order", "inversion (verb second), gern/lieber/am liebsten",
     "talk about hobbies, preferences and how often I do things", "lesson", None, None),
    (31, 3, "Separable Verbs & Daily Routine", "separable and inseparable prefixes",
     "describe my daily routine in order", "lesson", None, None),
    (32, 3, "The Imperative", "du/ihr/Sie imperative",
     "give instructions, directions and advice, and soften commands politely", "lesson", None, None),
    (33, 3, "The Perfekt I: haben + Regular Participles", "Perfekt with haben, regular participles",
     "say what I did with gestern, letzte Woche and vor …", "lesson", None, None),
    (34, 3, "The Perfekt II: Irregular Participles, sein, and war/hatte",
     "irregular participles, haben vs sein, war/hatte",
     "tell a short story about my weekend or a trip", "lesson", None, None),
    (35, 4, "Final A1 Assessment", None, "prove full A1 grammar and core vocabulary", "assessment", 1, 34),
]  # fmt: skip

LEARNED_UP_TO = 23


def upgrade() -> None:
    op.add_column("units", sa.Column("level", sa.String(length=16), nullable=True))
    op.add_column("units", sa.Column("unit_number", sa.Integer(), nullable=True))
    op.add_column("units", sa.Column("unit_title", sa.String(length=200), nullable=True))
    op.add_column("units", sa.Column("grammar", sa.Text(), nullable=True))
    op.add_column("units", sa.Column("goals", sa.Text(), nullable=True))
    op.add_column(
        "units",
        sa.Column("kind", sa.String(length=16), server_default="lesson", nullable=False),
    )
    op.add_column("units", sa.Column("review_from", sa.Integer(), nullable=True))
    op.add_column("units", sa.Column("review_to", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "kind_valid", "units", "kind IN ('lesson', 'checkpoint', 'assessment')"
    )

    conn = op.get_bind()
    upsert = sa.text(
        """
        INSERT INTO units (position, title, level, unit_number, unit_title, grammar, goals,
                           kind, review_from, review_to, learned_at, learned_via)
        VALUES (:position, :title, :level, :unit_number, :unit_title, :grammar, :goals,
                :kind, :review_from, :review_to,
                CASE WHEN :learned THEN now() END, CASE WHEN :learned THEN 'claude' END)
        ON CONFLICT (position) DO UPDATE SET
            level = EXCLUDED.level, unit_number = EXCLUDED.unit_number,
            unit_title = EXCLUDED.unit_title, grammar = EXCLUDED.grammar,
            goals = EXCLUDED.goals, kind = EXCLUDED.kind,
            review_from = EXCLUDED.review_from, review_to = EXCLUDED.review_to,
            learned_at = COALESCE(units.learned_at, EXCLUDED.learned_at),
            learned_via = COALESCE(units.learned_via, EXCLUDED.learned_via)
        """
    )
    for n, unit, title, grammar, goals, kind, rf, rt in LESSONS:
        level, unit_title = UNITS[unit]
        conn.execute(
            upsert,
            {
                "position": n, "title": title, "level": level, "unit_number": unit,
                "unit_title": unit_title, "grammar": grammar, "goals": goals, "kind": kind,
                "review_from": rf, "review_to": rt, "learned": n <= LEARNED_UP_TO,
            },
        )  # fmt: skip


def downgrade() -> None:
    op.execute(
        "DELETE FROM units WHERE level IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM unit_words WHERE unit_words.unit_id = units.id)"
    )
    op.drop_constraint("kind_valid", "units", type_="check")
    for col in (
        "review_to",
        "review_from",
        "kind",
        "goals",
        "grammar",
        "unit_title",
        "unit_number",
        "level",
    ):
        op.drop_column("units", col)  # fmt: skip
