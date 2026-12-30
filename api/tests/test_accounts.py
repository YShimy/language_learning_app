"""Sign-up, login, sessions and what each kind of key may do."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app import accounts, service
from app.db import get_engine
from app.main import OPEN_PATHS, app
from app.passwords import hash_password, verify_password
from app.throttle import Throttle
from tests.conftest import API_KEY, CONNECTOR_KEY, CRON_KEY, OWNER_ID

PASSWORD = "correct horse"


def bearer(token: str) -> dict:
    return {"authorization": f"Bearer {token}"}


def sql(statement: str, **params):
    with get_engine().begin() as conn:
        result = conn.execute(text(statement), params)
        return result.all() if result.returns_rows else None


@pytest.fixture
def claimed(anon):
    """The owner has set up their login, so sign-up is open. Gives their token."""
    body = {"username": "Boss", "password": PASSWORD}
    r = anon.post("/api/auth/claim", json=body, headers=bearer(API_KEY))
    assert r.status_code == 200, r.text
    return r.json()["token"]


def sign_up(client, username="Anna", **over):
    body = {"username": username, "password": PASSWORD, "remember": True} | over
    return client.post("/api/auth/signup", json=body)


def log_in(client, username="Anna", password=PASSWORD, remember=False):
    body = {"username": username, "password": password, "remember": remember}
    return client.post("/api/auth/login", json=body)


# --- Setting up ---------------------------------------------------------------------


def test_owner_claims_the_account_and_opens_sign_up(anon):
    status = anon.get("/api/auth/status").json()
    assert status["signup_open"] is False and "owner" in status["signup_note"]
    assert sign_up(anon).status_code == 403
    assert anon.get("/api/auth/me", headers=bearer(API_KEY)).json() == {
        "username": "owner", "is_admin": True, "needs_password": True,
    }  # fmt: skip
    # No password is set, so no password works.
    assert log_in(anon, "owner", "").status_code == 422
    assert log_in(anon, "owner", "None").status_code == 401

    body = {"username": "Boss", "password": PASSWORD}
    token = anon.post("/api/auth/claim", json=body, headers=bearer(API_KEY)).json()["token"]
    me = anon.get("/api/auth/me", headers=bearer(token)).json()
    assert me == {"username": "Boss", "is_admin": True, "needs_password": False}
    assert log_in(anon, "boss").status_code == 200
    assert anon.get("/api/auth/status").json() == {"signup_open": True, "signup_note": None}


def test_only_the_api_key_can_claim(anon, claimed):
    body = {"username": "Thief", "password": PASSWORD}
    anna = sign_up(anon).json()["token"]
    for token in (claimed, anna, CONNECTOR_KEY):
        assert anon.post("/api/auth/claim", json=body, headers=bearer(token)).status_code == 403
    assert anon.post("/api/auth/claim", json=body).status_code == 401
    taken = {**body, "username": "ANNA"}
    assert anon.post("/api/auth/claim", json=taken, headers=bearer(API_KEY)).status_code == 409


# --- Sign-up and login ----------------------------------------------------------------


def test_sign_up_starts_an_empty_account_in_the_users_time_zone(anon, claimed):
    r = sign_up(anon, timezone="Europe/Berlin")
    assert r.status_code == 200
    assert r.json()["user"] == {"username": "Anna", "is_admin": False, "needs_password": False}
    token = r.json()["token"]
    progress = anon.get("/api/progress", headers=bearer(token)).json()
    assert progress["timezone"] == "Europe/Berlin"
    assert (progress["streak"], progress["due_now"]) == (0, 0)
    ((stored,),) = sql("SELECT password_hash FROM users WHERE username = 'Anna'")
    assert stored.startswith("$argon2id$") and PASSWORD not in stored
    ((digest,),) = sql("SELECT token_hash FROM user_sessions s JOIN users u ON u.id = s.user_id"
                       " WHERE NOT u.is_admin")  # fmt: skip
    assert digest not in token and len(digest) == 64


@pytest.mark.parametrize(
    "body",
    [{"username": "ab"}, {"username": "has space"}, {"username": "x" * 25},
     {"username": "<b>x</b>"}, {"password": "short12"}, {"password": "x" * 129},
     {"timezone": "Mars/Base"}],
)  # fmt: skip
def test_sign_up_rejects_bad_input(anon, claimed, body):
    assert sign_up(anon, **body).status_code == 422


def test_usernames_are_unique_whatever_the_case(anon, claimed):
    assert sign_up(anon).status_code == 200
    for name in ("anna", "ANNA", "  Anna "):
        r = sign_up(anon, name)
        assert r.status_code == 409 and "taken" in r.json()["detail"]
    assert sign_up(anon, "Jürgen").status_code == 200
    assert sign_up(anon, "JÜRGEN").status_code == 409


def test_login_says_the_same_for_a_wrong_name_and_a_wrong_password(anon, claimed):
    sign_up(anon)
    wrong_password, wrong_name = log_in(anon, password="nope"), log_in(anon, "nobody")
    assert wrong_password.status_code == wrong_name.status_code == 401
    assert wrong_password.json() == wrong_name.json()
    assert log_in(anon, " anna ").status_code == 200


def test_sign_up_can_be_closed_and_fills_up(anon, claimed, monkeypatch):
    sql("UPDATE site_settings SET signup_open = false")
    assert sign_up(anon).status_code == 403
    sql("UPDATE site_settings SET signup_open = true")
    monkeypatch.setattr(accounts, "MAX_USERS", 1)
    assert sign_up(anon).status_code == 403 and "full" in sign_up(anon).json()["detail"]


# --- Sessions -----------------------------------------------------------------------


def expiry() -> timedelta:
    ((at,),) = sql("SELECT expires_at FROM user_sessions s JOIN users u ON u.id = s.user_id"
                   " WHERE username = 'Anna'")  # fmt: skip
    return at - datetime.now(UTC)


@pytest.mark.parametrize(
    ("remember", "lasts"), [(True, timedelta(days=90)), (False, timedelta(hours=12))]
)
def test_remember_me_decides_how_long_a_login_lasts(anon, claimed, monkeypatch, remember, lasts):
    token = sign_up(anon, remember=remember).json()["token"]
    assert abs(expiry() - lasts) < timedelta(minutes=1)

    # Using it later moves the end only if remembered.
    later = datetime.now(UTC) + timedelta(hours=11)
    monkeypatch.setattr(service, "now", lambda: later)
    assert anon.get("/api/auth/me", headers=bearer(token)).status_code == 200
    moved = expiry() - lasts
    assert (moved > timedelta(hours=10)) is remember

    past_the_end = datetime.now(UTC) + lasts + timedelta(hours=11, minutes=5)
    monkeypatch.setattr(service, "now", lambda: past_the_end)
    r = anon.get("/api/progress", headers=bearer(token))
    assert r.status_code == 401 and "Log in again" in r.json()["detail"]


def test_log_out_ends_the_session_on_the_server(anon, claimed):
    token = sign_up(anon).json()["token"]
    other = log_in(anon).json()["token"]
    assert anon.post("/api/auth/logout", headers=bearer(token)).status_code == 204
    assert anon.get("/api/auth/me", headers=bearer(token)).status_code == 401
    assert anon.get("/api/auth/me", headers=bearer(other)).status_code == 200


def test_changing_the_password_logs_other_devices_out(anon, claimed):
    phone = sign_up(anon).json()["token"]
    laptop = log_in(anon).json()["token"]
    change = {"current": "wrong", "new": "a new password"}
    r = anon.post("/api/auth/password", json=change, headers=bearer(phone))
    assert r.status_code == 403
    change["current"] = PASSWORD
    fresh = anon.post("/api/auth/password", json=change, headers=bearer(phone)).json()["token"]
    for old in (phone, laptop):
        assert anon.get("/api/auth/me", headers=bearer(old)).status_code == 401
    assert anon.get("/api/auth/me", headers=bearer(fresh)).status_code == 200
    assert log_in(anon).status_code == 401
    assert log_in(anon, password="a new password").status_code == 200


def test_deleting_an_account_needs_the_password_and_spares_the_owner(anon, claimed):
    token = sign_up(anon).json()["token"]
    words = {"words": [{"lemma": "Haus", "translation": "house"}]}
    anon.post("/api/import", json=words, headers=bearer(token))

    def delete(token: str, password: str) -> int:
        body = {"password": password}
        return anon.post("/api/auth/delete-account", json=body, headers=bearer(token)).status_code

    assert delete(token, "wrong") == 403
    assert delete(claimed, PASSWORD) == 403
    assert delete(token, PASSWORD) == 204
    assert anon.get("/api/auth/me", headers=bearer(token)).status_code == 401
    assert sql("SELECT count(*) FROM words") == [(0,)]
    assert sql("SELECT count(*) FROM users") == [(1,)]


# --- Guessing and floods ------------------------------------------------------------


def test_password_guessing_is_slowed_down_per_account(anon, claimed):
    sign_up(anon)
    for i in range(10):
        headers = {"cf-connecting-ip": f"10.0.0.{i}"}  # from many addresses
        body = {"username": "anna", "password": "guess"}
        assert anon.post("/api/auth/login", json=body, headers=headers).status_code == 401
    r = log_in(anon)
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
    assert "minutes" in r.json()["detail"]
    assert log_in(anon, "Boss").status_code == 200  # others are not affected


def test_sign_ups_from_one_address_are_limited(anon, claimed):
    codes = [sign_up(anon, f"user{i}").status_code for i in range(16)]
    assert codes == [200] * 15 + [429]


def test_visitors_behind_the_proxy_have_their_own_limit(anon, claimed, monkeypatch):
    monkeypatch.setattr("app.accounts.FAILED_BY_EDGE.limit", 40)

    def guess(i: int, visitor: str) -> int:
        headers = {"cf-connecting-ip": "10.0.0.1", "x-vercel-forwarded-for": visitor}
        body = {"username": f"nobody{i}", "password": "guess"}
        return anon.post("/api/auth/login", json=body, headers=headers).status_code

    assert [guess(i, "1.1.1.1") for i in range(31)] == [401] * 30 + [429]
    assert guess(50, "2.2.2.2") == 401  # someone else behind the same proxy
    # Inventing a new visitor for every guess still ends at the wider limit.
    assert [guess(100 + i, f"3.3.3.{i}") for i in range(10)] == [401] * 9 + [429]


def test_no_answer_may_be_cached(anon, claimed):
    paths = ("/healthz", "/api/auth/status", "/api/stats", "/widget/cards", "/api/nothing")
    for path in paths:
        for headers in ({}, bearer(claimed)):
            r = anon.get(path, headers=headers)
            assert r.headers["cache-control"] == "private, no-store", path


def test_throttle_window_slides_and_memory_is_bounded(monkeypatch):
    t = [0.0]
    limit = Throttle(2, 60, clock=lambda: t[0])
    limit.add("a"), limit.add("a")
    assert limit.wait("a") == 61 and limit.wait("b") == 0
    t[0] = 60.0
    assert limit.wait("a") == 0
    monkeypatch.setattr("app.throttle.MAX_KEYS", 5)
    for i in range(50):
        limit.add(f"k{i}")
    assert len(limit._events) <= 5


def test_password_hashes_are_salted_and_no_password_never_matches():
    a, b = hash_password("geheim123"), hash_password("geheim123")
    assert a != b and verify_password("geheim123", a) and not verify_password("Geheim123", a)
    assert not verify_password("", None) and not verify_password("anything", None)


def test_a_huge_body_is_refused(anon, claimed):
    r = anon.post("/api/auth/login", content=b"x" * 2_000_001)
    assert r.status_code == 413
    chunks = (b"x" * 100_000 for _ in range(30))  # no content-length
    assert anon.post("/api/auth/login", content=chunks).status_code == 413


# --- What each key may do ---------------------------------------------------------------


def api_routes() -> list[tuple[str, str]]:
    def walk(routes):
        for r in routes:
            inner = getattr(r, "original_router", None)
            if inner is not None:
                yield from walk(inner.routes)
            elif getattr(r, "methods", None):
                yield from ((m, r.path) for m in sorted(r.methods - {"HEAD"}))

    found = list(walk(app.routes))
    assert len(found) > 40, "the walk should see the app's routes"
    return found


def test_every_route_needs_a_login_unless_listed(anon):
    """A new route that forgets its login fails here."""
    fake = accounts.TOKEN_PREFIX + "a" * 43  # right shape, so it passes the front door
    for method, path in api_routes():
        url = (
            path.replace("{unit_id}", "1")
            .replace("{user_id}", "2")
            .replace("{item_id}", "1")
            .replace("{word_id}", "1")
        )
        url = url.replace("{kind}", "word").replace("{slug}", "x")
        if path in OPEN_PATHS:
            continue
        for headers in ({}, bearer(fake), bearer("wrong")):
            status = anon.request(method, url, headers=headers, json={}).status_code
            # These two want one of the shared keys, so any session gets "not you".
            keys_only = path.endswith(("send-reminders", "/claim")) and headers == bearer(fake)
            assert status == (403 if keys_only else 401), (method, path, headers)


def test_a_user_cannot_write_the_course_use_the_connector_or_send_reminders(anon, claimed):
    anna = bearer(sign_up(anon).json()["token"])
    for path in ("grammar/x", "drills/x", "missions/x", "dialogues/x", "units"):
        assert anon.put(f"/api/{path}", json={}, headers=anna).status_code == 403, path
        # The owner gets as far as the body being invalid.
        assert anon.put(f"/api/{path}", json={}, headers=bearer(claimed)).status_code == 422
    for token in (anna, bearer(claimed)):
        assert anon.post("/api/push/send-reminders", headers=token).status_code == 403
        assert anon.post("/mcp", json={}, headers=token).status_code == 401


def test_the_shared_keys_still_act_for_the_owner(anon, claimed):
    words = {"words": [{"lemma": "Haus", "translation": "house"}]}
    anon.post("/api/import", json=words, headers=bearer(API_KEY))
    for token in (API_KEY, CONNECTOR_KEY, claimed):
        assert anon.get("/api/stats", headers=bearer(token)).json()["words"] == 1
    assert sql("SELECT user_id FROM words") == [(OWNER_ID,)]
    assert anon.get("/api/stats", headers=bearer(CRON_KEY)).status_code == 401


def test_a_user_logs_in_over_http_and_sees_only_their_own_words(anon, claimed):
    anna, ben = (bearer(sign_up(anon, n).json()["token"]) for n in ("Anna", "Ben"))
    words = {"words": [{"lemma": "Haus", "translation": "house"}]}
    anon.post("/api/import", json=words, headers=anna)
    assert len(anon.get("/api/words", headers=anna).json()) == 1
    assert anon.get("/api/words", headers=ben).json() == []
