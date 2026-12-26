"""Grammar practice: the seeded A1 content, picking a round, grading, saving."""

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import text

from app import drills
from app.db import get_engine
from app.models import Drill, DrillProgress
from app.schemas import DrillIn, DrillTopicIn
from tests.conftest import HERE
from tests.test_connector import call, mcp_client  # noqa: F401

SEED = json.loads(
    (Path(HERE).parent / "migrations/data/0010_a1_grammar_drills.json").read_text(encoding="utf-8")
)
NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)


def topic(slug="test-topic", lesson=None, n=8, **over) -> dict:
    return {
        "slug": slug,
        "lesson": lesson,
        "title": slug,
        "summary": "s",
        "blocks": [{"type": "rule", "text": "r"}],
        "drills": [
            {
                "type": "fill_type",
                "prompt": f"{slug} {i} ___ (sein) hier.",
                "answer": "ist",
                "explanation": "why",
            }
            for i in range(n)
        ],
        **over,
    }


def save(client, body):
    r = client.put(f"/api/drills/{body['slug']}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def answer(client, exercise, outcome):
    ref = exercise["items"][0]
    body = {**ref, "exercise_type": exercise["type"], "outcome": outcome, "production": True}
    r = client.post("/api/session/results", json={"results": [body]})
    assert r.status_code == 200, r.text
    return r.json()


# --- Content ----------------------------------------------------------------------


@pytest.mark.parametrize("t", SEED, ids=lambda t: t["slug"])
def test_seeded_topic_is_valid(t):
    parsed = DrillTopicIn.model_validate(t)
    assert len(parsed.drills) == 12
    assert len({(d.type, d.prompt) for d in parsed.drills}) == 12
    assert {"fill_choose", "fix_type", "translate"} <= {d.type for d in parsed.drills}
    for d in parsed.drills:
        if d.type != "translate" and d.type != "reorder":
            assert d.translation, d.prompt


def test_seeded_reorder_alternatives_use_the_same_words():
    def words(s):
        return sorted(s.lower().rstrip(".?!").split())

    for t in SEED:
        for d in t["drills"]:
            if d["type"] == "reorder":
                for other in d.get("accept", []):
                    assert words(other) == words(d["answer"]), other


def test_a1_topics_only_need_a1_lessons():
    assert len({t["slug"] for t in SEED}) == len(SEED) == 22
    assert all(1 <= t["lesson"] <= 34 for t in SEED)


@pytest.mark.parametrize(
    "bad",
    [
        {"type": "fill_type", "prompt": "no gap", "answer": "x"},
        {"type": "fill_choose", "prompt": "a ___", "answer": "x", "options": ["y", "z"]},
        {"type": "fill_choose", "prompt": "a ___", "answer": "x", "options": ["x", "x"]},
        {"type": "fix_type", "prompt": "Same.", "answer": "Same."},
        {"type": "translate", "prompt": "Hi", "answer": "Hallo", "options": ["Hallo"]},
        {"type": "reorder", "prompt": "Hi", "answer": "Hallo du"},
    ],
)
def test_inconsistent_drills_are_rejected(bad):
    with pytest.raises(ValidationError):
        DrillIn.model_validate({"explanation": "why", **bad})


def test_mixed_is_a_reserved_slug():
    with pytest.raises(ValidationError):
        DrillTopicIn.model_validate(topic("mixed"))


# --- Picking a round --------------------------------------------------------------


def drill(n, topic_id=1, seen=False, right=False, due_in=0, ease=2.5):
    progress = DrillProgress(
        ease=ease, interval_days=1, repetitions=1 if right else 0,
        due_at=NOW + timedelta(days=due_in),
    )  # fmt: skip
    return drills.Asked(
        Drill(id=n, topic_id=topic_id, position=n, content={}), progress if seen else None
    )


def test_topic_round_is_due_then_unasked_then_shakiest():
    ds = [
        drill(1, seen=True, right=True, due_in=5, ease=2.6),
        drill(2, seen=True, right=True, due_in=5, ease=1.9),
        drill(3),
        drill(4),
        drill(5, seen=True, due_in=-1),
    ]
    assert [d.drill.id for d in drills.pick_topic_drills(ds, 10, NOW)] == [5, 3, 4, 2, 1]


def test_mixed_round_covers_every_topic_before_repeating_one():
    topics = [[drill(t * 100 + i, topic_id=t) for i in range(12)] for t in range(1, 6)]
    picked = drills.pick_mixed_drills(topics, 7, NOW, random.Random(1))
    assert len(picked) == 7
    assert {d.drill.topic_id for d in picked} == {1, 2, 3, 4, 5}


def test_mixed_round_prefers_weak_topics():
    strong = [drill(100 + i, 1, seen=True, right=True, due_in=9) for i in range(5)]
    weak = [drill(200 + i, 2, seen=True, due_in=-1) for i in range(5)]
    picked = drills.pick_mixed_drills([strong, weak], 1, NOW, random.Random(1))
    assert picked[0].drill.topic_id == 2


# --- API --------------------------------------------------------------------------


def test_practise_a_topic_and_become_solid(client):
    save(client, topic(n=10))
    assert client.get("/api/drills").json()[0]["seen"] == 0

    session = client.get("/api/session", params={"drill": "test-topic", "limit": 10}).json()
    assert len(session["exercises"]) == 10
    first = session["exercises"][0]
    assert first["prompt"] == "test-topic 0 _____ (sein) hier."
    assert first["audio"] == "test-topic 0 ist hier."  # the cue is not read aloud
    assert first["items"][0]["kind"] == "drill"

    for i, ex in enumerate(session["exercises"]):
        progress = answer(client, ex, "wrong" if i < 2 else "correct")["progress"]
    assert progress["today"]["done"] == 10  # counts towards the daily goal
    assert progress["due_now"] == 0  # but never joins the due reviews

    got = client.get("/api/drills/test-topic").json()
    assert (got["seen"], got["right"], got["due"], got["solid"]) == (10, 8, 0, True)
    assert got["blocks"][0]["text"] == "r"


def test_mixed_skips_topics_whose_lesson_is_not_learned(client, course):
    save(client, topic("known", lesson=15))
    save(client, topic("later", lesson=34))
    session = client.get("/api/session", params={"drill": "mixed", "limit": 50}).json()
    assert len(session["exercises"]) == 8
    assert all(e["prompt"].startswith("known") for e in session["exercises"])
    assert [t["unlocked"] for t in client.get("/api/drills").json()] == [True, False]


def test_unknown_topic_is_404(client):
    assert client.get("/api/drills/nope").status_code == 404
    assert client.get("/api/session", params={"drill": "nope"}).status_code == 404
    assert client.get("/api/session", params={"drill": "mixed"}).json()["exercises"] == []


def test_resave_keeps_progress_of_unchanged_drills(client):
    body = topic(n=8)
    save(client, body)
    ex = client.get("/api/session", params={"drill": "test-topic", "limit": 1}).json()
    answer(client, ex["exercises"][0], "correct")

    body["drills"] = body["drills"][:6] + [{**body["drills"][7], "prompt": "Neu ___ (sein)."}]
    body["drills"][0]["explanation"] = "better"
    saved = save(client, body)
    assert saved == {"slug": "test-topic", "created": False, "drills": 7, "kept": 6}
    got = client.get("/api/drills/test-topic").json()
    assert (got["total"], got["right"]) == (7, 1)


def test_chapter_comes_from_the_slug_or_else_the_lesson(client):
    from tests.test_grammar import chapter

    client.put("/api/grammar/akkusativ-direct-object", json=chapter(lesson=15))
    save(client, topic("by-lesson", lesson=15))
    save(client, topic("by-slug", lesson=3, chapter="akkusativ-direct-object"))
    save(client, topic("none", lesson=3, chapter="not-written"))
    slugs = {
        s: (client.get(f"/api/drills/{s}").json()["chapter"] or {}).get("slug")
        for s in ("by-lesson", "by-slug", "none")
    }
    assert slugs == {
        "by-lesson": "akkusativ-direct-object",
        "by-slug": "akkusativ-direct-object",
        "none": None,
    }


def test_every_seeded_topic_builds_exercises(client):
    for t in SEED:
        save(client, t)
        params = {"drill": t["slug"], "limit": 50}
        built = client.get("/api/session", params=params).json()["exercises"]
        assert len(built) == 12
        for ex in built:
            assert "___" not in ex["audio"] and "(" not in ex["audio"], ex["audio"]


def test_connector_saves_practice_and_reports_weak_topics(client, mcp_client):  # noqa: F811
    assert call(mcp_client, "save_grammar_practice", topic=topic())["created"] is True
    ex = client.get("/api/session", params={"drill": "test-topic", "limit": 1}).json()
    answer(client, ex["exercises"][0], "wrong")
    weak = call(mcp_client, "get_today_plan")["weak_grammar_topics"]
    assert weak == [{"title": "test-topic", "answered": 1, "right_last_time": 0, "exercises": 8}]


def test_migration_seeds_all_topics():
    """The migration ran in the session fixture; its rows were cleared after, so
    run the same file through a downgrade and upgrade and count."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(f"{HERE}/../alembic.ini")
    command.downgrade(cfg, "0009")
    command.upgrade(cfg, "0010")
    with get_engine().begin() as conn:
        counts = conn.execute(
            text("SELECT (SELECT count(*) FROM drill_topics), (SELECT count(*) FROM drills)")
        ).one()
    command.upgrade(cfg, "head")  # later migrations add the A2 topics
    assert tuple(counts) == (22, 264)
