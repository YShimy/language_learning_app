"""The seeded A2 lessons: valid for the app, complete, and quiet until learned."""

import json
from pathlib import Path

import pytest
from sqlalchemy import text

from app.db import get_engine
from app.schemas import ChapterIn, DialogueIn, DrillTopicIn, MissionIn, UnitIn
from tests.conftest import HERE, load_course_migration
from tests.test_course import by_pos

LESSONS = json.loads(
    (Path(HERE).parent / "migrations/data/0013_a2_lessons.json").read_text(encoding="utf-8")
)
CHECKPOINTS = {41, 47, 53, 59, 65, 71, 74}
A1_DATA = Path(HERE).parent / "migrations/data"


@pytest.fixture
def a2(course):
    migration = load_course_migration("0013_a2_lessons")

    def run():
        with get_engine().begin() as conn:
            # The seed reads units as they were at 0013, before accounts (0015).
            conn.execute(text("ALTER TABLE units ADD COLUMN learned_at timestamptz"))
            migration.seed(conn, LESSONS)
            conn.execute(text("ALTER TABLE units DROP COLUMN learned_at"))

    return run


def test_every_a2_lesson_is_written():
    assert [x["lesson"] for x in LESSONS] == list(range(36, 75))
    for x in LESSONS:
        assert {"mission", "dialogue"} <= x.keys()
        full = {"chapter", "practice", "words"} <= x.keys()
        assert full == (x["lesson"] not in CHECKPOINTS)


@pytest.mark.parametrize("x", LESSONS, ids=lambda x: str(x["lesson"]))
def test_lesson_is_valid(x):
    n = x["lesson"]
    assert MissionIn.model_validate(x["mission"]).lesson == n
    dialogue = DialogueIn.model_validate(x["dialogue"])
    assert dialogue.lesson == n
    assert len({s.voice for s in dialogue.speakers}) == 2
    assert {line.speaker for line in dialogue.lines} == {0, 1}
    if n in CHECKPOINTS:
        return
    chapter = ChapterIn.model_validate(x["chapter"])
    assert chapter.lesson == n and chapter.blocks[0].type == "decision"
    assert sum(b.type == "example" for b in chapter.blocks) >= 6
    practice = DrillTopicIn.model_validate(x["practice"])
    assert practice.lesson == n and practice.chapter == chapter.slug
    assert len({d.type for d in practice.drills}) == 5 and len(practice.drills) >= 12
    unit = UnitIn(position=n, words=x["words"])
    assert 12 <= len(unit.words) <= 20
    for w in unit.words:
        assert w.cloze and w.example_translation and (w.article or w.pos != "noun"), w.lemma


def test_slugs_and_words_are_unique():
    talk = json.loads((A1_DATA / "0012_a1_conversation.json").read_text(encoding="utf-8"))
    topics = json.loads((A1_DATA / "0010_a1_grammar_drills.json").read_text(encoding="utf-8"))
    for kind, a1 in (
        ("chapter", []),
        ("practice", topics),
        ("mission", talk["missions"]),
        ("dialogue", talk["dialogues"]),
    ):
        slugs = [x[kind]["slug"] for x in LESSONS if kind in x] + [r["slug"] for r in a1]
        assert len(set(slugs)) == len(slugs), kind
    words = [(w.get("article"), w["lemma"]) for x in LESSONS for w in x.get("words", [])]
    assert len(set(words)) == len(words)


def test_seeded_lessons_are_ready_but_not_due(client, a2):
    a2()
    u = by_pos(client)
    assert all(u[x["lesson"]]["status"] == "ready" for x in LESSONS if "words" in x)
    assert u[36]["chapter"] == "perfekt-review" and not u[36]["learned"]
    assert client.get("/api/stats").json()["words"] == 0
    assert client.get("/api/reviews/due").json() == []
    assert not any(t["unlocked"] for t in client.get("/api/drills").json())
    assert not any(m["unlocked"] for m in client.get("/api/missions").json())

    client.post(f"/api/units/{u[36]['id']}/learn")
    words = next(x["words"] for x in LESSONS if x["lesson"] == 36)
    assert client.get("/api/stats").json()["words"] == len(words)
    assert [t["lesson"] for t in client.get("/api/drills").json() if t["unlocked"]] == [36]


def test_a_lesson_prepared_by_hand_is_left_alone(client, a2):
    mine = {"position": 36, "words": [{"lemma": "mein Wort", "translation": "my word"}]}
    assert client.put("/api/units", json=mine).status_code == 200
    a2()
    u = by_pos(client)
    assert (u[36]["words"], u[36]["chapter"]) == (1, None)
    assert u[37]["words"] > 1
