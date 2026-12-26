from tests.test_connector import call, mcp_client, rpc  # noqa: F401


def by_pos(client):
    return {u["position"]: u for u in client.get("/api/units").json()}


def words(*items):
    return {"words": [
        {"article": a, "lemma": lemma, "translation": tr, "topic": topic}
        for a, lemma, tr, topic in items
    ]}  # fmt: skip


def test_seeded_plan_is_valid_and_complete(course):
    nums = [row[0] for row in course.LESSONS]
    assert nums == list(range(1, 75))
    kinds = {row[0]: row[5] for row in course.LESSONS}
    assert kinds[9] == kinds[21] == "checkpoint" and kinds[35] == "assessment"
    assert [n for n in nums if n > 35 and kinds[n] != "lesson"] == [41, 47, 53, 59, 65, 71, 74]
    assert kinds[74] == "assessment"
    for n, *_, kind, rf, rt in course.LESSONS:
        assert (rf is None and rt is None) if kind == "lesson" else 1 <= rf < rt == n - 1
    assert all(len(row[2]) <= 200 for row in course.LESSONS)


def test_statuses_and_grouping(client, course):
    u = by_pos(client)
    assert u[15]["status"] == "learned" and u[15]["learned_via"] == "claude"
    assert u[15]["level"] == "A1.1" and u[15]["unit_title"] == "A1.1 Everyday Basics"
    assert u[21]["status"] == "learned" and (u[21]["review_from"], u[21]["review_to"]) == (10, 20)
    assert u[24]["status"] == "planned" and u[24]["words"] == 0
    assert u[35]["status"] == "review"
    assert u[36]["level"] == "A2.1" and u[36]["status"] == "planned"
    assert u[74]["level"] == "A2.2" and u[74]["status"] == "review"


def test_learned_lesson_counts_its_words_by_number_not_title(client, course):
    r = client.post("/api/import", json=words(
        ("der", "Hund", "dog", "Lesson 15: Accusative"),
        (None, "eins", "one", "Lesson 1: Greetings & introductions"),
    ))  # fmt: skip
    assert r.status_code == 200, r.text
    u = by_pos(client)
    assert u[15]["words"] == 1  # stored topic "Accusative" vs plan title "The Accusative Case"
    assert u[1]["words"] == 1  # "Lesson 1:" never picks up "Lesson 15:"


def test_revise_one_lesson_and_a_checkpoint_range(client, course):
    client.post("/api/import", json=words(
        (None, "eins", "one", "Lesson 1: Greetings"),
        (None, "sehen", "to see", "Lesson 15: Accusative"),
        (None, "kochen", "to cook", "Lesson 10: Regular verbs"),
        (None, "können", "can", "Lesson 22: Modals"),
    ))  # fmt: skip

    def lemmas(lesson):
        ex = client.get("/api/session", params={"lesson": lesson, "limit": 20}).json()["exercises"]
        refs = {(i["kind"], i["id"]) for e in ex for i in e["items"]}
        all_words = {w["id"]: w["lemma"] for w in client.get("/api/words").json()}
        return {all_words[i] for k, i in refs if k == "word"}

    assert lemmas(1) == {"eins"}
    assert lemmas(21) == {"sehen", "kochen"}  # checkpoint 2 revises lessons 10-20


def test_planned_lesson_is_never_new_and_cannot_be_learned(client, course):
    u = by_pos(client)
    assert client.post(f"/api/units/{u[24]['id']}/learn").status_code == 409


def test_save_unit_keeps_plan_title_and_makes_lesson_ready(client, course):
    body = {
        "position": 24,
        "title": "Something else",
        "words": [{"article": "der", "lemma": "Freund", "translation": "friend"}],
    }
    assert client.put("/api/units", json=body).status_code == 200
    u = by_pos(client)[24]
    assert u["title"].startswith("The Dative Case") and u["status"] == "ready"
    assert client.put("/api/units", json={**body, "position": 21}).status_code == 409  # checkpoint
    assert client.put("/api/units", json={**body, "position": 15}).status_code == 200  # learned
    off_plan = {"position": 90, "words": body["words"]}
    assert client.put("/api/units", json=off_plan).status_code == 409  # needs a title


def test_connector_names_next_lesson_and_lists_course(mcp_client, course):  # noqa: F811
    plan = call(mcp_client, "get_today_plan")
    nxt = plan["next_to_prepare"]
    assert nxt["position"] == 24 and "dative" in nxt["grammar"]
    lessons = call(mcp_client, "get_course")
    items = lessons["result"] if isinstance(lessons, dict) else lessons
    assert len(items) == 74 and items[23]["status"] == "planned"
