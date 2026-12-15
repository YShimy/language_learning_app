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


def test_learned_unit_cannot_be_replaced_and_resave_replaces_staged(client):
    uid = client.put("/api/units", json=unit()).json()["id"]
    client.put(
        "/api/units",
        json=unit(words=[{"lemma": "Rechnung", "article": "die", "translation": "bill"}]),
    )
    assert client.get(f"/api/units/{uid}").json()["words"] == 1
    client.post(f"/api/units/{uid}/learn")
    assert client.put("/api/units", json=unit()).status_code == 409
    assert client.post("/api/units/999/learn").status_code == 404


def test_connector_save_unit_and_today_plan(mcp_client):  # noqa: F811
    saved = call(mcp_client, "save_unit", unit=unit())
    assert saved["position"] == 24
    plan = call(mcp_client, "get_today_plan")
    assert [u["position"] for u in plan["lessons_ready_to_learn"]] == [24]
    assert plan["lessons_learned_in_app"] == []
