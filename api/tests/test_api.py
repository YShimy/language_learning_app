from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.db import get_engine
from app.models import Word

WORDS = {
    "words": [
        {"article": "der", "lemma": "Vater", "plural": "Väter", "translation": "father"},
        {"lemma": "fahren", "translation": "to drive"},
    ],
    "mistakes": [{"wrong": "Ich habe ein Bruder.", "correct": "Ich habe einen Bruder."}],
}


def test_probes_are_open(anon):
    assert anon.get("/healthz").json() == {"status": "ok"}
    assert anon.get("/readyz").status_code == 200


def test_api_requires_key(anon):
    assert anon.get("/api/stats").status_code == 401
    assert anon.get("/api/stats", headers={"authorization": "Bearer wrong"}).status_code == 401


def test_cron_key_only_works_for_send_reminders(anon):
    from tests.conftest import CRON_KEY

    cron = {"authorization": f"Bearer {CRON_KEY}"}
    assert anon.post("/api/push/send-reminders", headers=cron).status_code == 200
    assert anon.get("/api/stats", headers=cron).status_code == 401
    assert anon.get("/api/push/send-reminders", headers=cron).status_code == 401


def test_cors_preflight_works_without_key(anon):
    r = anon.options(
        "/api/stats",
        headers={
            "origin": "https://app.example",
            "access-control-request-method": "GET",
            "access-control-request-headers": "authorization",
        },
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "https://app.example"


def test_cors_rejects_other_origins(anon):
    r = anon.options(
        "/api/stats",
        headers={"origin": "https://evil.example", "access-control-request-method": "GET"},
    )
    assert "access-control-allow-origin" not in r.headers


def test_import_is_idempotent_for_words(client):
    first = client.post("/api/import", json=WORDS).json()
    assert (first["words_created"], first["mistakes_created"]) == (2, 1)

    again = client.post("/api/import", json=WORDS).json()
    assert (again["words_created"], again["words_updated"]) == (0, 2)
    assert again["mistakes_seen_again"] == 1

    assert client.get("/api/stats").json() == {"due_now": 3, "words": 2, "mistakes": 1}
    assert client.get("/api/mistakes").json()[0]["times_seen"] == 2


def test_import_text(client):
    body = "WORTSCHATZ\ndie Mutter, die Mütter = mother\nkaputt\n"
    r = client.post("/api/import/text", content=body, headers={"content-type": "text/plain"})
    assert r.status_code == 200
    assert r.json()["words_created"] == 1
    assert r.json()["skipped"][0]["line"] == "kaputt"


def test_import_validates_input(client):
    r = client.post("/api/import", json={"words": [{"lemma": "x", "translation": ""}]})
    assert r.status_code == 422


def test_review_flow(client):
    client.post("/api/import", json=WORDS)
    cards = client.get("/api/reviews/due").json()
    assert len(cards) == 3
    vater = next(c for c in cards if c["back"].startswith("der Vater"))
    assert vater == {
        "kind": "word",
        "id": vater["id"],
        "front": "father",
        "back": "der Vater, die Väter",
        "note": None,
    }

    graded = client.post(f"/api/reviews/word/{vater['id']}", json={"grade": 4}).json()
    assert graded["interval_days"] == 1

    remaining = client.get("/api/reviews/due").json()
    assert vater["id"] not in [c["id"] for c in remaining if c["kind"] == "word"]
    assert client.get("/api/stats").json()["due_now"] == 2


def test_due_list_skips_future_items(client):
    client.post("/api/import", json=WORDS)
    with get_engine().begin() as conn:
        conn.execute(update(Word).values(due_at=datetime.now(UTC) + timedelta(days=3)))
    assert [c["kind"] for c in client.get("/api/reviews/due").json()] == ["mistake"]


def test_grade_errors(client):
    assert client.post("/api/reviews/word/999", json={"grade": 4}).status_code == 404
    assert client.post("/api/reviews/word/1", json={"grade": 9}).status_code == 422
    assert client.post("/api/reviews/lesson/1", json={"grade": 4}).status_code == 422


def test_backfill_spreads_due_dates_and_can_be_rerun(client):
    later = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    body = {
        "backfill": True,
        "words": [
            {"article": "der", "lemma": "Hund", "translation": "dog"},
            {"article": "die", "lemma": "Katze", "translation": "cat", "due_at": later},
        ],
        "mistakes": [{"wrong": "Er kannt", "correct": "Er kann", "due_at": later}],
    }
    first = client.post("/api/import", json=body).json()
    assert (first["words_created"], first["mistakes_created"]) == (2, 1)
    assert client.get("/api/stats").json()["due_now"] == 1  # only der Hund

    # Re-running changes nothing: no schedule reset, no mistake counted twice.
    body["words"][1]["due_at"] = datetime.now(UTC).isoformat()
    again = client.post("/api/import", json=body).json()
    assert (again["words_created"], again["mistakes_unchanged"]) == (0, 1)
    assert client.get("/api/stats").json()["due_now"] == 1
    assert client.get("/api/mistakes").json()[0]["times_seen"] == 1
