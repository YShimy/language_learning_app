from datetime import UTC, datetime, timedelta

from sqlalchemy import text, update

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


def test_cors_preflight_allows_put_for_settings_and_stars(anon):
    # The web app changes the goal and stars words with PUT; a browser blocks it
    # unless the preflight allows the method.
    for path in ("/api/settings", "/api/words/1/star"):
        r = anon.options(
            path,
            headers={
                "origin": "https://app.example",
                "access-control-request-method": "PUT",
                "access-control-request-headers": "authorization,content-type",
            },
        )
        assert r.status_code == 200, path
        assert "PUT" in r.headers["access-control-allow-methods"], path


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


def test_import_stores_exercise_fields_and_new_words_are_due(client):
    body = {
        "words": [
            {
                "lemma": "fahren",
                "translation": "to drive",
                "pos": "verb",
                "example": "Er fährt nach Berlin.",
                "example_translation": "He is going to Berlin.",
                "cloze": "fährt",
            }
        ]
    }
    client.post("/api/import", json=body)
    word = client.get("/api/words").json()[0]
    assert (word["pos"], word["cloze"]) == ("verb", "fährt")
    # A word imported by any path must show up in review straight away.
    assert [c["id"] for c in client.get("/api/reviews/due").json()] == [word["id"]]


def test_reimporting_the_examples_file_keeps_review_schedules(client):
    import json
    from pathlib import Path

    data = Path(__file__).resolve().parents[2] / "data"
    base = json.loads((data / "backfill-lessons-01-23.json").read_text())
    extra = json.loads((data / "examples-v2.json").read_text())
    client.post("/api/import", json=base)

    # Review one word so its schedule differs from the untouched ones.
    first = client.get("/api/reviews/due").json()[0]
    client.post(f"/api/reviews/word/{first['id']}", json={"grade": 5})

    def schedule():
        with get_engine().connect() as conn:
            rows = conn.execute(
                text("SELECT id, ease, interval_days, repetitions, due_at FROM words ORDER BY id")
            ).all()
        return [tuple(r) for r in rows]

    before = schedule()
    result = client.post("/api/import", json=extra).json()
    assert (result["words_created"], result["words_updated"]) == (0, len(extra["words"]))
    assert schedule() == before
    assert all(w["example_translation"] for w in client.get("/api/words?limit=1000").json())


def _seed_words(client, n=8):
    words = [
        {"lemma": f"Wort{i}", "article": "der", "translation": f"word{i}", "pos": "noun"}
        for i in range(n)
    ]
    client.post("/api/import", json={"words": words})
    return client.get("/api/words").json()


def test_session_serves_due_items_and_extra_practice(client):
    _seed_words(client, 8)
    session = client.get("/api/session?limit=20").json()
    assert session["due_total"] == 8
    graded = [i["id"] for e in session["exercises"] for i in e["items"]]
    assert sorted(graded) == sorted(set(graded)) and len(graded) == 8

    # Nothing due -> empty, unless asked to keep going.
    for e in session["exercises"]:
        for item in e["items"]:
            client.post(f"/api/reviews/word/{item['id']}", json={"grade": 5})
    assert client.get("/api/session").json()["exercises"] == []
    assert len(client.get("/api/session?extra=true&limit=3").json()["exercises"]) == 3


def test_session_results_grade_with_first_attempt_and_log_the_outcome(client):
    word = _seed_words(client, 2)[0]
    batch = {
        "results": [
            {"kind": "word", "id": word["id"], "exercise_type": "type_german",
             "outcome": "wrong", "production": True},
            # Same item again in the same request: ignored.
            {"kind": "word", "id": word["id"], "exercise_type": "type_german",
             "outcome": "correct", "production": True},
            {"kind": "word", "id": 99999, "exercise_type": "choose_de_en", "outcome": "correct"},
        ]
    }  # fmt: skip
    out = client.post("/api/session/results", json=batch).json()
    assert (out["graded"], out["missing"]) == (1, 1)
    assert out["progress"]["today"]["done"] == 1
    with get_engine().connect() as conn:
        row = conn.execute(
            text("SELECT grade, exercise_type, outcome FROM review_log WHERE item_id = :i"),
            {"i": word["id"]},
        ).one()
        due = conn.execute(
            text("SELECT interval_days, repetitions FROM words WHERE id = :i"), {"i": word["id"]}
        ).one()
    assert tuple(row) == (1, "type_german", "wrong")
    assert tuple(due) == (1, 0)  # failed: back tomorrow, repetitions reset


def test_session_results_reject_unknown_outcomes(client):
    bad = {"results": [{"kind": "word", "id": 1, "exercise_type": "type_german", "outcome": "ok"}]}
    assert client.post("/api/session/results", json=bad).status_code == 422


def _answer_all(client, words, outcome="correct"):
    results = [
        {"kind": "word", "id": w["id"], "exercise_type": "choose_de_en", "outcome": outcome}
        for w in words
    ]
    return client.post("/api/session/results", json={"results": results}).json()


def test_progress_starts_empty_and_goal_met_starts_a_streak(client):
    words = _seed_words(client, 6)
    client.put("/api/settings", json={"daily_goal": 5, "timezone": "Africa/Cairo"})
    p = client.get("/api/progress").json()
    assert (p["today"], p["streak"], p["timezone"]) == (
        {"done": 0, "goal": 5, "met": False},
        0,
        "Africa/Cairo",
    )

    partway = _answer_all(client, words[:3])["progress"]
    assert (partway["today"]["done"], partway["today"]["met"], partway["streak"]) == (3, False, 0)

    done = _answer_all(client, words[3:])["progress"]
    assert (done["today"]["done"], done["today"]["met"], done["streak"]) == (6, True, 1)
    assert done["week"][-1]["met"] is True and len(done["week"]) == 7


def test_changing_the_goal_rejudges_today_only(client):
    words = _seed_words(client, 4)
    client.put("/api/settings", json={"daily_goal": 10})
    _answer_all(client, words)
    assert client.get("/api/progress").json()["today"]["met"] is False
    assert client.put("/api/settings", json={"daily_goal": 4}).json()["today"]["met"] is True
    assert client.put("/api/settings", json={"daily_goal": 50}).json()["today"]["met"] is False


def test_settings_validation(client):
    assert client.put("/api/settings", json={"timezone": "Mars/Base"}).status_code == 422
    assert client.put("/api/settings", json={"daily_goal": 0}).status_code == 422
    assert client.put("/api/settings", json={"streak_reminder_hour": 24}).status_code == 422
    assert (
        client.put("/api/settings", json={"streak_reminder_hour": 20}).json()[
            "streak_reminder_hour"
        ]
        == 20
    )


def test_vocab_strength_difficulty_and_stars(client):
    words = _seed_words(client, 4)
    fresh, learning, strong, hard = (w["id"] for w in words)
    assert {w["strength"] for w in client.get("/api/words").json()} == {"new"}

    client.post(f"/api/reviews/word/{learning}", json={"grade": 4})
    with get_engine().begin() as conn:
        conn.execute(text("UPDATE words SET interval_days = 30 WHERE id = :i"), {"i": strong})
    for _ in range(2):
        client.post(f"/api/reviews/word/{hard}", json={"grade": 1})

    by_id = {w["id"]: w for w in client.get("/api/words").json()}
    assert by_id[fresh]["strength"] == "new" and not by_id[fresh]["difficult"]
    assert by_id[learning]["strength"] == "learning" and not by_id[learning]["difficult"]
    assert by_id[strong]["strength"] == "strong"
    assert by_id[hard]["lapses"] == 2 and by_id[hard]["difficult"]

    assert client.put(f"/api/words/{fresh}/star", json={"starred": True}).status_code == 204
    assert {w["id"] for w in client.get("/api/words").json() if w["starred"]} == {fresh}
    assert client.put("/api/words/9999/star", json={"starred": True}).status_code == 404


def test_session_can_practise_one_lesson(client):
    body = {
        "words": [
            {"lemma": "a", "translation": "A", "topic": "Lesson 1: Greetings"},
            {"lemma": "b", "translation": "B", "topic": "Lesson 1: Greetings"},
            {"lemma": "c", "translation": "C", "topic": "Lesson 2: Numbers"},
            {"lemma": "d", "translation": "D", "topic": "Lesson 2: Numbers"},
        ]
    }
    client.post("/api/import", json=body)
    # Nothing is due yet for these (just imported means due now); push them out first.
    with get_engine().begin() as conn:
        conn.execute(text("UPDATE words SET due_at = now() + interval '30 days'"))
    session = client.get("/api/session", params={"topic": "Lesson 2: Numbers"}).json()
    ids = {i["id"] for e in session["exercises"] for i in e["items"]}
    topics = {w["id"]: w["topic"] for w in client.get("/api/words").json()}
    assert ids and all(topics[i] == "Lesson 2: Numbers" for i in ids)


def test_widget_cards_are_open_and_vocabulary_only(anon):
    from tests.conftest import API_KEY

    key = {"authorization": f"Bearer {API_KEY}"}
    words = [
        {"article": "der", "lemma": "Tisch", "plural": "Tische", "translation": "table",
         "example": "Der Tisch ist groß.", "example_translation": "The table is big."},
        {"lemma": "gehen", "translation": "to go"},
    ]  # fmt: skip
    assert anon.post("/api/import", json={"words": words}, headers=key).status_code == 200
    r = anon.get("/widget/cards")  # no key: the widget can't hold one
    assert r.status_code == 200
    cards = r.json()["cards"]
    assert {c["lemma"] for c in cards} == {"Tisch", "gehen"}
    fields = {"article", "lemma", "plural", "pos", "translation", "example", "example_translation"}
    assert set(cards[0]) == fields
    # Everything else still needs the key.
    assert anon.get("/api/words").status_code == 401


def test_widget_cards_rotate_every_few_hours():
    from sqlalchemy.orm import Session

    from app import service
    from app.db import get_engine
    from app.models import Word

    with Session(get_engine()) as db:
        db.add_all(Word(user_id=1, lemma=f"wort{i}", translation=f"word {i}") for i in range(60))
        db.commit()
        _check_rotation(db, service)


def _check_rotation(db, service):
    first = [c["lemma"] for c in service.widget_cards(db, 1, 30, slot=1)["cards"]]
    again = [c["lemma"] for c in service.widget_cards(db, 1, 30, slot=1)["cards"]]
    later = [c["lemma"] for c in service.widget_cards(db, 1, 30, slot=2)["cards"]]
    assert first == again  # stable within one window, so a reload doesn't jump
    assert first != later  # a new window brings a different set
    assert len(set(first) | set(later)) > 30
