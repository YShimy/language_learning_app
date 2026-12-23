"""course: A2 lesson plans (lessons 36-74)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-23 15:00:00

Continues the course plan of 0008 with A2.1 and A2.2. Only the plan is seeded:
each lesson's words and grammar chapter are written when the learner reaches it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UNITS = {
    5: ("A2.1", "Telling My Story"),
    6: ("A2.1", "Health, Home & Opinions"),
    7: ("A2.1", "Describing & Comparing"),
    8: ("A2.2", "Work, Study & Plans"),
    9: ("A2.2", "Travel, City & Memories"),
    10: ("A2.2", "People, Media & Everyday Culture"),
    11: ("A2.2", "Final A2 Assessment"),
}

# (lesson, unit, title, grammar, goals, kind, review_from, review_to)
LESSONS = [
    (36, 5, "What Happened This Week", "Perfekt review (haben vs sein, separable, inseparable, -ieren), zuerst/dann/danach/zum Schluss",
     "tell a story in order for one minute without notes", "lesson", None, None),
    (37, 5, "Linking Ideas: Studies & Free Time", "und, aber, oder, denn, sondern (verb stays second)",
     "answer in linked sentences instead of single short ones", "lesson", None, None),
    (38, 5, "Giving Reasons", "weil, verb at the end",
     "answer \"Warum?\" about my studies, my city and learning German", "lesson", None, None),
    (39, 5, "Childhood & School", "Präteritum of modal verbs (konnte, musste, durfte, wollte, sollte)",
     "say what I could, had to and wasn't allowed to do as a child", "lesson", None, None),
    (40, 5, "Family, Friends & Relationships", "possessives in accusative and dative, -s with names, von + dative, genitive (recognise only)",
     "describe the people close to me and what we do together", "lesson", None, None),
    (41, 5, "Checkpoint 3 — My Story", None,
     "hold a 5-minute conversation about my past, my family and my reasons", "checkpoint", 36, 40),
    (42, 6, "Health & Habits", "wenn (condition and repeated events), wenn-clause first",
     "say what hurts and what I do when I'm ill or stressed", "lesson", None, None),
    (43, 6, "Saying What I Think", "dass after glauben, finden, denken, hoffen",
     "give an opinion, agree and disagree politely", "lesson", None, None),
    (44, 6, "Feelings & Daily Life", "reflexive verbs, accusative and dative (sich)",
     "say how I feel and describe my morning in detail", "lesson", None, None),
    (45, 6, "Advice & Polite Requests", "Konjunktiv II: könnte, sollte, würde, hätte, wäre",
     "make an appointment, ask a favour and give a friend advice", "lesson", None, None),
    (46, 6, "My Home & Moving In", "two-way prepositions review, stellen/stehen, legen/liegen, setzen/sitzen, hängen",
     "describe my room and tell someone where to put things", "lesson", None, None),
    (47, 6, "Checkpoint 4 — Health, Home & Opinions", None,
     "handle a doctor's visit and a flat viewing as roleplays", "checkpoint", 42, 46),
    (48, 7, "Comparing Cities & Transport", "comparative, als vs so … wie",
     "compare two cities or two ways to travel and pick one", "lesson", None, None),
    (49, 7, "The Best & the Most", "superlative (am …-sten, der/die/das …-ste)",
     "recommend the best place, food or film and say why", "lesson", None, None),
    (50, 7, "Describing People & Things I", "adjective endings after der/die/das, nominative and accusative",
     "point out exactly which person or thing I mean", "lesson", None, None),
    (51, 7, "Describing People & Things II", "adjective endings after ein/kein/mein, nominative and accusative",
     "describe what I'm wearing, looking for or selling", "lesson", None, None),
    (52, 7, "Shopping Problems & Complaints", "welch-, dies-, was für ein, der/die/das as pronouns",
     "return a faulty product and explain the problem", "lesson", None, None),
    (53, 7, "Checkpoint 5 — A2.1 Review", None,
     "prove readiness for A2.2 in a mixed grammar test and an 8-minute conversation", "checkpoint", 36, 52),
    (54, 8, "Jobs & Decisions", "deshalb, trotzdem (verb straight after)",
     "talk about my studies, my internship and the job I want", "lesson", None, None),
    (55, 8, "Asking Politely for Information", "indirect questions with W-words and ob",
     "ask for information at an office and on the phone", "lesson", None, None),
    (56, 8, "Interests & Expectations", "verbs with fixed prepositions (warten auf, sich freuen auf/über, sich interessieren für)",
     "say what I'm interested in, waiting for and looking forward to", "lesson", None, None),
    (57, 8, "Asking About Interests", "worauf, wofür, darauf, dafür; auf wen for people",
     "keep a conversation going with follow-up questions", "lesson", None, None),
    (58, 8, "Goals & Purpose", "um … zu, damit",
     "explain why I'm learning something and what I plan next", "lesson", None, None),
    (59, 8, "Checkpoint 6 — Job Interview", None,
     "get through a simple 8-minute job interview", "checkpoint", 54, 58),
    (60, 9, "Trips & Timelines", "time prepositions: seit, vor, ab, bis, von … bis, in",
     "say how long I've done something and plan a trip with dates", "lesson", None, None),
    (61, 9, "Memories", "als vs wenn for the past",
     "tell a childhood or travel memory with a beginning, middle and end", "lesson", None, None),
    (62, 9, "Finding My Way", "durch, an … vorbei, bis zu, gegenüber, um … herum",
     "give a full route and react when a train is late or cancelled", "lesson", None, None),
    (63, 9, "Gifts, Lending & Restaurants", "dative + accusative objects together, order of pronouns",
     "give, lend, recommend and order for other people", "lesson", None, None),
    (64, 9, "Hotels & Travel Reviews", "adjective endings in the dative",
     "book a room, complain politely and describe the stay", "lesson", None, None),
    (65, 9, "Checkpoint 7 — Travel", None,
     "plan a trip, solve a problem on the way and tell the story afterwards", "checkpoint", 60, 64),
    (66, 10, "Who Is That?", "relative clauses in the nominative",
     "explain who someone is or what a word means without using English", "lesson", None, None),
    (67, 10, "Things I Like & Use", "relative clauses in the accusative; dative (recognise only)",
     "talk about films, apps and things I use every day", "lesson", None, None),
    (68, 10, "Celebrations & Invitations", "jemand, niemand, etwas, nichts, jeder; einer, keiner, welche",
     "invite people, accept, decline and compare festivals", "lesson", None, None),
    (69, 10, "How Things Work", "passive in the present (recognise, simple use)",
     "explain how a dish or a product is made", "lesson", None, None),
    (70, 10, "News & Short Stories", "Präteritum of common verbs (ging, kam, sagte, gab; recognise)",
     "understand a short news story and retell it in the Perfekt", "lesson", None, None),
    (71, 10, "Checkpoint 8 — People & Media", None,
     "discuss a film, a festival and a news story for 10 minutes", "checkpoint", 66, 70),
    (72, 11, "Planning Something Together", "Wollen wir …?, Lass uns …, wie wäre es mit … (suggesting, refusing, agreeing)",
     "agree on a plan with someone whose calendar differs from mine", "lesson", None, None),
    (73, 11, "Talking & Writing About My Life", "mixed review of main and subordinate clauses",
     "speak for 2 minutes about my life, and write a short message and an email", "lesson", None, None),
    (74, 11, "Final A2 Assessment", None,
     "pass a full practice exam in the Goethe A2 format: reading, listening, writing and speaking", "assessment", 36, 73),
]  # fmt: skip


def upgrade() -> None:
    # A lesson number already in use keeps its title, words and learned state.
    upsert = sa.text(
        """
        INSERT INTO units (position, title, level, unit_number, unit_title, grammar, goals,
                           kind, review_from, review_to)
        VALUES (:position, :title, :level, :unit_number, :unit_title, :grammar, :goals,
                :kind, :review_from, :review_to)
        ON CONFLICT (position) DO UPDATE SET
            level = EXCLUDED.level, unit_number = EXCLUDED.unit_number,
            unit_title = EXCLUDED.unit_title, grammar = EXCLUDED.grammar,
            goals = EXCLUDED.goals, kind = EXCLUDED.kind,
            review_from = EXCLUDED.review_from, review_to = EXCLUDED.review_to
        """
    )
    conn = op.get_bind()
    for n, unit, title, grammar, goals, kind, rf, rt in LESSONS:
        level, unit_title = UNITS[unit]
        conn.execute(
            upsert,
            {
                "position": n, "title": title, "level": level, "unit_number": unit,
                "unit_title": unit_title, "grammar": grammar, "goals": goals, "kind": kind,
                "review_from": rf, "review_to": rt,
            },
        )  # fmt: skip


def downgrade() -> None:
    # Lessons that already have words stay.
    op.execute(
        "DELETE FROM units WHERE position BETWEEN 36 AND 74"
        " AND NOT EXISTS (SELECT 1 FROM unit_words WHERE unit_words.unit_id = units.id)"
    )
