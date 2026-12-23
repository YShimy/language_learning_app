"""Conversation practice: seeded content, missions, dialogues, say it aloud, and
that none of it reaches the daily session."""

import json
from pathlib import Path

import pytest

from app import talk
from app.schemas import DialogueIn, MissionIn
from tests.conftest import HERE
from tests.test_connector import call, mcp_client, rpc  # noqa: F401
from tests.test_drills import save as save_topic
from tests.test_drills import topic

SEED = json.loads(
    (Path(HERE).parent / "migrations/data/0012_a1_conversation.json").read_text(encoding="utf-8")
)
MISSIONS = {m["lesson"]: m for m in SEED["missions"]}
DIALOGUE = SEED["dialogues"][0]


def put(client, kind, body):
    r = client.put(f"/api/{kind}/{body['slug']}", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def add_word(client, lemma, example, translation):
    r = client.post(
        "/api/import",
        json={
            "words": [
                {
                    "lemma": lemma,
                    "translation": lemma,
                    "example": example,
                    "example_translation": translation,
                }
            ]
        },
    )
    assert r.status_code == 200, r.text


# --- Content ----------------------------------------------------------------------


def test_every_a1_lesson_has_one_mission():
    assert [m["lesson"] for m in SEED["missions"]] == list(range(1, 36))


@pytest.mark.parametrize("m", SEED["missions"], ids=lambda m: m["slug"])
def test_seeded_mission_is_valid(m):
    MissionIn.model_validate(m)


@pytest.mark.parametrize("d", SEED["dialogues"], ids=lambda d: d["slug"])
def test_seeded_dialogue_is_valid(d):
    parsed = DialogueIn.model_validate(d)
    assert len({s.voice for s in parsed.speakers}) == 2  # two voices to tell apart
    assert {line.speaker for line in parsed.lines} == {0, 1}


def test_seeded_slugs_are_unique():
    for rows in SEED.values():
        assert len({r["slug"] for r in rows}) == len(rows)


# --- Missions ----------------------------------------------------------------------


def test_mission_prompt_carries_the_whole_mission(client):
    m = MISSIONS[27]
    put(client, "missions", m)
    got = client.get(f"/api/missions/{m['slug']}").json()
    for text in [m["situation"], m["partner"], m["opener"], m["slug"], *m["goals"]]:
        assert text in got["prompt"]
    assert "finish_mission" in got["prompt"] and "FEHLER" in got["prompt"]


def test_unlocking_and_the_suggested_mission(client, course):
    for n in (22, 9, 24, 35):
        put(client, "missions", MISSIONS[n])
    # Lessons 1-23 are learned; checkpoint 9 covers 1-8; 35 covers 1-34.
    unlocked = {m["lesson"]: m["unlocked"] for m in client.get("/api/missions").json()}
    assert unlocked == {9: True, 22: True, 24: False, 35: False}
    assert call(client, "get_mission")["lesson"] == 22
    client.post(f"/api/missions/{MISSIONS[22]['slug']}/done")
    assert call(client, "get_mission")["lesson"] == 9
    assert call(client, "get_today_plan")["suggested_mission"]["lesson"] == 9


def test_finish_mission_saves_mistakes_for_review(client):
    m = MISSIONS[27]
    put(client, "missions", m)
    done = call(
        client,
        "finish_mission",
        slug=m["slug"],
        goals_reached=3,
        feedback="Clear and polite.",
        mistakes=[
            {"wrong": "Die Jacke passt mich nicht.", "correct": "Die Jacke passt mir nicht."}
        ],
    )
    assert done["times_done"] == 1 and done["saved"]["mistakes_created"] == 1
    got = client.get(f"/api/missions/{m['slug']}").json()
    assert (got["goals_reached"], got["feedback"]) == (3, "Clear and polite.")
    assert client.get("/api/stats").json()["due_now"] == 1


def test_unknown_mission_is_an_error(client):
    assert client.get("/api/missions/nope").status_code == 404
    assert client.post("/api/missions/nope/done").status_code == 404
    args = {"slug": "nope", "goals_reached": 1, "feedback": "x"}
    result = rpc(client, "tools/call", {"name": "finish_mission", "arguments": args})["result"]
    assert result["isError"]


def test_replacing_content_keeps_history(client):
    m = MISSIONS[1]
    assert put(client, "missions", m)["created"]
    client.post(f"/api/missions/{m['slug']}/done")
    assert not put(client, "missions", {**m, "title": "New title"})["created"]
    [got] = client.get("/api/missions").json()
    assert (got["title"], got["times_done"]) == ("New title", 1)


# --- Dialogues ----------------------------------------------------------------------


def test_dialogue_result(client):
    put(client, "dialogues", DIALOGUE)
    assert client.get(f"/api/dialogues/{DIALOGUE['slug']}").json()["lines"] == DIALOGUE["lines"]
    r = client.post(f"/api/dialogues/{DIALOGUE['slug']}/result", json={"correct": 2})
    assert (r.json()["times_done"], r.json()["last_correct"]) == (1, 2)


def test_dialogue_answer_must_be_an_option(client):
    bad = json.loads(json.dumps(DIALOGUE))
    bad["questions"][0]["answer"] = "something else"
    assert client.put(f"/api/dialogues/{bad['slug']}", json=bad).status_code == 422


# --- Say it aloud ---------------------------------------------------------------------


def test_aloud_uses_known_words_and_learned_grammar_only(client, course):
    add_word(client, "wohnen", "Wir wohnen hier.", "We live here.")
    add_word(client, "ja", "Ja!", "Yes!")  # one word: nothing to build
    sentence = {"type": "translate", "prompt": "I am here.", "explanation": "x"}
    for slug, lesson, answer in (("learned", 5, "Ich bin hier."), ("later", 30, "Ich war hier.")):
        body = topic(slug, lesson=lesson)
        body["drills"].append({**sentence, "answer": answer})
        save_topic(client, body)
    got = client.get("/api/aloud?limit=50").json()
    assert {i["answer"] for i in got} == {"Wir wohnen hier.", "Ich bin hier."}


def test_aloud_asks_missed_sentences_first(client):
    for n in range(6):
        add_word(client, f"wort{n}", f"Das ist Wort {n}.", f"That is word {n}.")
    items = client.get("/api/aloud?limit=6").json()
    ratings = ["said", "said", "missed", "almost"]  # two are never answered
    answers = [
        {"kind": i["kind"], "id": i["id"], "rating": r}
        for i, r in zip(items, ratings, strict=False)
    ]
    assert client.post("/api/aloud/answers", json={"answers": answers}).status_code == 204

    def ids(limit):
        return {i["id"] for i in client.get(f"/api/aloud?limit={limit}").json()}

    assert ids(2) == {items[2]["id"], items[3]["id"]}
    assert ids(4) == {i["id"] for i in items[2:]}


def test_time_grows_with_the_sentence():
    assert talk.seconds_for("Ich bin müde.") < talk.seconds_for(
        "Am Wochenende gehe ich oft mit Freunden ins Kino."
    )


# --- Kept out of the daily session ------------------------------------------------------


def test_drill_and_listening_never_touch_the_daily_session(client):
    add_word(client, "wohnen", "Wir wohnen hier.", "We live here.")
    put(client, "dialogues", DIALOGUE)
    plan = call(client, "get_today_plan")
    before = [client.get(p).json() for p in ("/api/progress", "/api/stats", "/api/reviews/due")]

    [item] = client.get("/api/aloud").json()
    answer = {"kind": item["kind"], "id": item["id"], "rating": "missed"}
    client.post("/api/aloud/answers", json={"answers": [answer]})
    client.post(f"/api/dialogues/{DIALOGUE['slug']}/result", json={"correct": 0})

    after = [client.get(p).json() for p in ("/api/progress", "/api/stats", "/api/reviews/due")]
    assert after == before
    assert call(client, "get_today_plan") == plan
    assert call(client, "get_progress")["today_answers"] == 0
