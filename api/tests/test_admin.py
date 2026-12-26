"""The admin screen: list users, reset a password, delete a user, close sign-up."""

from tests.conftest import CONNECTOR_KEY, OWNER_ID
from tests.test_accounts import PASSWORD, bearer, claimed, log_in, sign_up, sql  # noqa: F401
from tests.test_talk import MISSIONS


def users(client, token) -> dict:
    overview = client.get("/api/admin/users", headers=bearer(token)).json()
    return {u["username"]: u for u in overview["users"]}


def test_admin_sees_activity_but_no_answers(anon, claimed):  # noqa: F811
    anna = sign_up(anon).json()["token"]
    sql(
        "INSERT INTO daily_activity (user_id, day, exercises_done, goal, goal_met)"
        " SELECT id, (now() AT TIME ZONE 'utc')::date, 20, 20, true FROM users"
        " WHERE username = 'Anna'"
    )
    overview = anon.get("/api/admin/users", headers=bearer(claimed)).json()
    assert overview["signup_open"] is True and overview["max_users"] == 100
    seen = users(anon, claimed)
    assert set(seen) == {"Boss", "Anna"}
    assert (seen["Anna"]["streak"], seen["Anna"]["lessons"]) == (1, 0)
    assert seen["Anna"]["is_admin"] is False
    assert seen["Anna"]["last_seen_at"] is not None
    assert set(seen["Anna"]) == {
        "id", "username", "is_admin", "created_at", "last_seen_at", "streak", "lessons",
    }  # fmt: skip
    for token in (anna, CONNECTOR_KEY):
        assert anon.get("/api/admin/users", headers=bearer(token)).status_code == 403


def test_reset_password_gives_a_new_one_and_ends_sessions(anon, claimed):  # noqa: F811
    anna = sign_up(anon).json()["token"]
    for _ in range(10):  # locked out by her own wrong guesses
        log_in(anon, password="forgotten")
    path = f"/api/admin/users/{users(anon, claimed)['Anna']['id']}/reset-password"
    assert anon.post(path, headers=bearer(anna)).status_code == 403
    password = anon.post(path, headers=bearer(claimed)).json()["password"]
    assert len(password) == 14 and password != PASSWORD
    assert anon.get("/api/auth/me", headers=bearer(anna)).status_code == 401
    assert log_in(anon).status_code == 401
    assert log_in(anon, password=password).status_code == 200


def test_delete_a_user_but_never_the_owner(anon, claimed):  # noqa: F811
    anna = sign_up(anon).json()["token"]
    words = {"words": [{"lemma": "Haus", "translation": "house"}]}
    anon.post("/api/import", json=words, headers=bearer(anna))
    anna_id = users(anon, claimed)["Anna"]["id"]
    delete = f"/api/admin/users/{anna_id}"
    assert anon.delete(delete, headers=bearer(anna)).status_code == 403
    assert anon.delete(f"/api/admin/users/{OWNER_ID}", headers=bearer(claimed)).status_code == 403
    assert anon.delete(delete, headers=bearer(claimed)).status_code == 204
    assert anon.delete(delete, headers=bearer(claimed)).status_code == 404
    assert anon.get("/api/auth/me", headers=bearer(anna)).status_code == 401
    assert sql("SELECT count(*) FROM words") == [(0,)]


def test_admin_closes_and_opens_sign_up(anon, claimed):  # noqa: F811
    for is_open, status in ((False, 403), (True, 200)):
        body = {"signup_open": is_open}
        r = anon.put("/api/admin/settings", json=body, headers=bearer(claimed))
        assert r.status_code == 204
        assert sign_up(anon).status_code == status


def test_only_the_owners_mission_text_mentions_the_connector(anon, claimed):  # noqa: F811
    m = MISSIONS[1]
    anna = sign_up(anon).json()["token"]
    anon.put(f"/api/missions/{m['slug']}", json=m, headers=bearer(claimed))
    texts = [
        anon.get(f"/api/missions/{m['slug']}", headers=bearer(t)).json()["prompt"]
        for t in (claimed, anna)
    ]
    assert "finish_mission" in texts[0] and "finish_mission" not in texts[1]
    for prompt in texts:
        assert "FEHLER" in prompt and m["opener"] in prompt and "report" not in prompt
