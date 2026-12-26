"""One user must never see or change another user's data. The owner gets some of
everything; then a new user reads every endpoint and tries every write, also with
the owner's ids."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import accounts
from app.db import get_engine
from app.models import User
from tests.conftest import OWNER_ID
from tests.test_drills import topic
from tests.test_push import SUB
from tests.test_talk import DIALOGUE, MISSIONS

MISSION = MISSIONS[1]
PERSONAL = (
    "words", "mistakes", "review_log", "push_subscriptions", "app_settings", "daily_activity",
    "aloud_answers", "unit_progress", "drill_progress", "mission_progress", "dialogue_progress",
)  # fmt: skip


@pytest.fixture
def as_anna(client):
    """Call it, and every later request comes from Anna, a brand-new user with a
    real login: nothing in between is faked. Gives her user id."""

    def switch() -> int:
        with Session(get_engine()) as db:
            anna = User(username="anna")
            db.add(anna)
            db.flush()
            anna_id = anna.id
            token = accounts.start_session(db, anna, True, datetime.now(UTC))
        client.headers["authorization"] = f"Bearer {token}"
        return anna_id

    return switch


def rows_of(user_id: int) -> dict[str, list]:
    with get_engine().connect() as conn:
        return {
            t: sorted(
                str(r)
                for r in conn.execute(text(f"SELECT * FROM {t} WHERE user_id = :u"), {"u": user_id})
            )
            for t in PERSONAL
        }


@pytest.fixture
def owner_data(client, course):
    """The owner with progress in every personal table."""
    client.put("/api/grammar/akkusativ-direct-object", json=_chapter())
    client.put("/api/drills/test-topic", json=topic(lesson=15))
    client.put(f"/api/missions/{MISSION['slug']}", json=MISSION)
    client.put(f"/api/dialogues/{DIALOGUE['slug']}", json=DIALOGUE)
    words = [
        {"lemma": f"wort{i}", "translation": f"secret{i}", "topic": "Lesson 1: Greetings",
         "example": f"Das ist wort{i}.", "example_translation": f"That is {i}.",
         "cloze": f"wort{i}"}
        for i in range(6)
    ]  # fmt: skip
    mistake = {"wrong": "falsch", "correct": "richtig", "chapter": "akkusativ-direct-object"}
    client.post("/api/import", json={"words": words, "mistakes": [mistake]})
    client.put("/api/units", json={"position": 24, "words": [{"lemma": "neu", "translation": "n"}]})
    unit = next(u for u in client.get("/api/units").json() if u["position"] == 24)
    client.post(f"/api/units/{unit['id']}/learn")
    ids = {
        "unit": unit["id"],
        "word": client.get("/api/words").json()[0]["id"],
        "mistake": client.get("/api/mistakes").json()[0]["id"],
        "drill": _drill_id(client),
    }
    results = [
        {"kind": k, "id": ids[k], "exercise_type": "fix_type", "outcome": "correct",
         "production": True}
        for k in ("word", "mistake", "drill")
    ]  # fmt: skip
    client.post("/api/session/results", json={"results": results})
    client.put(f"/api/words/{ids['word']}/star", json={"starred": True})
    client.put("/api/settings", json={"daily_goal": 5, "timezone": "Africa/Cairo"})
    client.post(f"/api/missions/{MISSION['slug']}/done")
    client.post(f"/api/dialogues/{DIALOGUE['slug']}/result", json={"correct": 1})
    said = {"kind": "word", "id": ids["word"], "rating": "said"}
    client.post("/api/aloud/answers", json={"answers": [said]})
    client.post("/api/push/subscribe", json=SUB)
    assert all(rows_of(OWNER_ID).values()), "the owner should have a row in every table"
    return ids


def _chapter():
    from tests.test_grammar import chapter

    return chapter(lesson=15)


def _drill_id(client) -> int:
    ex = client.get("/api/session", params={"drill": "test-topic", "limit": 1}).json()
    return ex["exercises"][0]["items"][0]["id"]


def test_a_new_user_starts_from_zero(client, owner_data, as_anna):
    as_anna()
    assert client.get("/api/reviews/due").json() == []
    assert client.get("/api/words").json() == []
    assert client.get("/api/mistakes").json() == []
    assert client.get("/api/stats").json() == {"due_now": 0, "words": 0, "mistakes": 0}
    assert client.get("/api/aloud").json() == []
    progress = client.get("/api/progress").json()
    assert (progress["streak"], progress["best_streak"], progress["today"]["done"]) == (0, 0, 0)
    assert (progress["today"]["goal"], progress["timezone"]) == (20, "UTC")
    assert not any(d["done"] or d["met"] for d in progress["week"])
    for params in ({}, {"extra": True}, {"lesson": 1}, {"topic": "Lesson 1: Greetings"},
                   {"chapter": "akkusativ-direct-object"}, {"drill": "mixed"}):  # fmt: skip
        assert client.get("/api/session", params=params).json()["exercises"] == [], params

    # The course is all there, and none of it is learned.
    units = client.get("/api/units").json()
    assert len(units) == 74 and not any(u["learned"] or u["learned_via"] for u in units)
    unit = client.get(f"/api/units/{owner_data['unit']}").json()
    assert (unit["status"], unit["words"], len(unit["preview"])) == ("ready", 1, 1)
    (chapter,) = client.get("/api/grammar").json()
    assert chapter["mistakes"] == 0
    assert client.get(f"/api/grammar/{chapter['slug']}").json()["mistakes"] == []
    (drills,) = client.get("/api/drills").json()
    assert (drills["total"], drills["seen"], drills["right"]) == (8, 0, 0)
    assert not client.get("/api/drills/test-topic").json()["seen"]
    (mission,) = client.get("/api/missions").json()
    assert (mission["times_done"], mission["unlocked"]) == (0, False)
    assert client.get(f"/api/missions/{MISSION['slug']}").json()["times_done"] == 0
    (dialogue,) = client.get("/api/dialogues").json()
    assert (dialogue["times_done"], dialogue["last_correct"]) == (0, None)
    assert client.get(f"/api/dialogues/{DIALOGUE['slug']}").json()["times_done"] == 0


def test_a_user_cannot_touch_someone_elses_rows(client, owner_data, as_anna):
    before = rows_of(OWNER_ID)
    anna = as_anna()

    for kind in ("word", "mistake"):
        path = f"/api/reviews/{kind}/{owner_data[kind]}"
        assert client.post(path, json={"grade": 1}).status_code == 404
    assert client.put(f"/api/words/{owner_data['word']}/star", json={"starred": False}).is_error
    results = [
        {"kind": k, "id": owner_data[k], "exercise_type": "fix_type", "outcome": "wrong",
         "production": True}
        for k in ("word", "mistake", "drill")
    ]  # fmt: skip
    graded = client.post("/api/session/results", json={"results": results}).json()
    assert (graded["graded"], graded["missing"]) == (1, 2)  # only the shared drill, on her own row
    same_words = [{"lemma": "wort0", "translation": "mine"}, {"lemma": "neu", "translation": "x"}]
    same_mistake = {"wrong": "falsch", "correct": "richtig"}
    client.post("/api/import", json={"words": same_words, "mistakes": [same_mistake]})
    client.put("/api/settings", json={"daily_goal": 50, "timezone": "Europe/Berlin"})
    client.post(f"/api/units/{owner_data['unit']}/learn")
    client.post(f"/api/missions/{MISSION['slug']}/done")
    client.post(f"/api/dialogues/{DIALOGUE['slug']}/result", json={"correct": 0})
    said = {"kind": "word", "id": owner_data["word"], "rating": "missed"}
    client.post("/api/aloud/answers", json={"answers": [said]})
    client.post("/api/push/unsubscribe", json={"endpoint": SUB["endpoint"]})
    client.post("/api/push/subscribe", json={**SUB, "endpoint": "https://push.example/anna"})

    assert rows_of(OWNER_ID) == before
    hers = rows_of(anna)
    assert all(hers.values()) and len(hers["words"]) == 2


def test_progress_shows_on_the_detail_pages_too(client, owner_data):
    """Regression: looking progress up by a key in the wrong column order found nothing."""
    assert client.get(f"/api/missions/{MISSION['slug']}").json()["times_done"] == 1
    assert client.get(f"/api/dialogues/{DIALOGUE['slug']}").json()["last_correct"] == 1


def test_the_widget_and_the_connector_stay_the_owners(client, owner_data, as_anna, anon):
    from tests.test_connector import call

    as_anna()
    client.post("/api/import", json={"words": [{"lemma": "geheim", "translation": "secret"}]})
    assert client.get("/api/stats").json()["words"] == 1
    assert "geheim" not in {c["lemma"] for c in anon.get("/widget/cards").json()["cards"]}
    assert call(client, "search_words", query="geheim")["result"] == []
    assert call(client, "get_today_plan")["known_words"] == 7


def test_one_device_reminds_only_its_latest_user(client, owner_data, as_anna):
    """Two people sharing a phone: the push endpoint follows the last to turn it on."""
    anna = as_anna()
    client.post("/api/push/subscribe", json=SUB)
    assert rows_of(OWNER_ID)["push_subscriptions"] == []
    assert len(rows_of(anna)["push_subscriptions"]) == 1
