from tests.test_connector import call, mcp_client, rpc  # noqa: F401


def unit(**over):
    base = {
        "position": 24,
        "title": "Im Restaurant",
        "words": [
            {
                "article": "die",
                "lemma": "Speisekarte",
                "plural": "Speisekarten",
                "translation": "menu",
            },
            {"article": "der", "lemma": "Kellner", "plural": "Kellner", "translation": "waiter"},
        ],
    }
    return {**base, **over}


def test_staged_words_stay_out_of_reviews_until_learned(client):
    saved = client.put("/api/units", json=unit()).json()
    assert saved["words"] == 2 and saved["learned"] is False
    assert client.get("/api/stats").json()["words"] == 0
    assert client.get("/api/reviews/due").json() == []

    preview = client.get(f"/api/units/{saved['id']}").json()
    assert [w["lemma"] for w in preview["preview"]] == ["Speisekarte", "Kellner"]

    done = client.post(f"/api/units/{saved['id']}/learn").json()
    assert done["words_added"] == 2 and done["topic"] == "Lesson 24: Im Restaurant"
    assert client.get("/api/stats").json()["words"] == 2
    assert len(client.get("/api/reviews/due").json()) == 2
    topics = {w["topic"] for w in client.get("/api/words").json()}
    assert topics == {"Lesson 24: Im Restaurant"}
    assert client.get("/api/units").json()[0]["learned_via"] == "app"


def test_learning_twice_keeps_schedules_and_existing_topic(client):
    client.post(
        "/api/import",
        json={
            "words": [
                {
                    "article": "der",
                    "lemma": "Kellner",
                    "translation": "waiter",
                    "topic": "Lesson 3: Old",
                }
            ]
        },
    )
    first = client.get("/api/words").json()[0]
    client.post(f"/api/reviews/word/{first['id']}", json={"grade": 5})
    uid = client.put("/api/units", json=unit()).json()["id"]
    client.post(f"/api/units/{uid}/learn")
    again = client.post(f"/api/units/{uid}/learn").json()
    assert again["words_added"] == 0
    by_lemma = {w["lemma"]: w for w in client.get("/api/words").json()}
    assert by_lemma["Kellner"]["topic"] == "Lesson 3: Old"
    assert by_lemma["Speisekarte"]["topic"] == "Lesson 24: Im Restaurant"
    due = {c["front"] for c in client.get("/api/reviews/due").json()}
    assert "waiter" not in due  # reviewed already, schedule untouched


def test_resave_replaces_staged_words_but_only_adds_once_learned(client):
    uid = client.put("/api/units", json=unit()).json()["id"]
    client.put(
        "/api/units",
        json=unit(words=[{"lemma": "Rechnung", "article": "die", "translation": "bill"}]),
    )
    assert client.get(f"/api/units/{uid}").json()["words"] == 1
    client.post(f"/api/units/{uid}/learn")
    # Learned: Rechnung stays, with the correction, and the new words are offered.
    fixed = {"lemma": "Rechnung", "article": "die", "translation": "bill, invoice"}
    grown = client.put("/api/units", json=unit(words=[*unit()["words"], fixed])).json()
    assert (grown["learned"], grown["words"], grown["new_words"]) == (True, 1, 2)
    preview = {
        w["lemma"]: w["translation"] for w in client.get(f"/api/units/{uid}").json()["preview"]
    }
    assert set(preview) == {"Rechnung", "Speisekarte", "Kellner"}
    assert preview["Rechnung"] == "bill, invoice"
    assert client.post(f"/api/units/{uid}/learn").json()["words_added"] == 2
    assert client.get("/api/units").json()[0]["new_words"] == 0
    assert client.post("/api/units/999/learn").status_code == 404


def test_connector_save_unit_and_today_plan(mcp_client):  # noqa: F811
    saved = call(mcp_client, "save_unit", unit=unit())
    assert saved["position"] == 24
    plan = call(mcp_client, "get_today_plan")
    assert [u["position"] for u in plan["lessons_ready_to_learn"]] == [24]
    assert plan["lessons_learned_in_app"] == []


def test_a_lesson_with_exercises_but_no_words_can_be_learned(client, course):
    """Lesson 24 has only a grammar topic: it opens, and its session is that topic."""
    from tests.test_drills import topic

    unit_24 = lambda: next(u for u in client.get("/api/units").json() if u["position"] == 24)  # noqa: E731
    assert unit_24()["status"] == "planned"
    client.put("/api/drills/test-topic", json=topic(lesson=24))
    u = unit_24()
    assert (u["status"], u["practice"], u["words"]) == ("ready", "test-topic", 0)
    session = lambda n: client.get("/api/session", params={"lesson": n}).json()["exercises"]  # noqa: E731
    assert session(24) == []  # not learned yet, so nothing from it is asked
    assert client.post(f"/api/units/{u['id']}/learn").status_code == 200
    asked = session(24)
    assert len(asked) == 8 and {e["items"][0]["kind"] for e in asked} == {"drill"}
