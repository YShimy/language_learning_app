import json
from datetime import UTC, date, datetime

import pytest
from pywebpush import WebPushException
from requests import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.models import AppSettings, DailyActivity, PushSubscription, User
from app.push import send_reminders
from tests.conftest import OWNER_ID

SUB = {
    "endpoint": "https://push.example/abc",
    "keys": {"p256dh": "BPub", "auth": "secret"},
    "timezone": "Africa/Cairo",  # UTC+2 in December
    "reminder_hour": 19,
}
# 17:30 UTC = 19:30 in Cairo
AFTER = datetime(2026, 12, 14, 17, 30, tzinfo=UTC)
BEFORE = datetime(2026, 12, 14, 16, 30, tzinfo=UTC)


class FakeSend:
    def __init__(self, status: int | None = None):
        self.calls, self.status = [], status

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if self.status:
            response = Response()
            response.status_code = self.status
            raise WebPushException("push service said no", response=response)


@pytest.fixture
def db(client):
    client.post("/api/push/subscribe", json=SUB)
    with Session(get_engine()) as session:
        yield session


def test_subscribe_upserts_and_validates(client):
    assert client.get("/api/push/public-key").json()["public_key"]
    assert client.post("/api/push/subscribe", json=SUB).status_code == 204
    assert client.post("/api/push/subscribe", json={**SUB, "reminder_hour": 8}).status_code == 204
    assert (
        client.post("/api/push/subscribe", json={**SUB, "timezone": "Mars/Base"}).status_code == 422
    )
    with Session(get_engine()) as s:
        assert [x.reminder_hour for x in s.scalars(select(PushSubscription))] == [8]


def test_sends_once_per_local_day_after_the_hour(db):
    send = FakeSend()
    assert send_reminders(db, get_settings(), BEFORE, send).not_yet == 1
    assert send_reminders(db, get_settings(), AFTER, send).sent == 1
    assert send_reminders(db, get_settings(), AFTER, send).sent == 0  # repeated cron run
    assert len(send.calls) == 1
    assert send.calls[0]["subscription_info"]["endpoint"] == SUB["endpoint"]


def test_skips_when_todays_goal_is_met(db):
    db.add(
        DailyActivity(
            user_id=OWNER_ID, day=date(2026, 12, 14), exercises_done=20, goal=20, goal_met=True
        )
    )
    db.commit()
    send = FakeSend()
    run = send_reminders(db, get_settings(), AFTER, send)
    assert (run.sent, run.skipped_studied, len(send.calls)) == (0, 1, 0)
    assert db.scalar(select(PushSubscription)).last_sent_on == date(2026, 12, 14)


def test_some_practice_below_the_goal_still_gets_the_reminder(db):
    db.add(
        DailyActivity(
            user_id=OWNER_ID, day=date(2026, 12, 14), exercises_done=5, goal=20, goal_met=False
        )
    )
    db.commit()
    send = FakeSend()
    assert send_reminders(db, get_settings(), AFTER, send).sent == 1
    assert "15 more" in json.loads(send.calls[0]["data"])["body"]


def _streak_of_three(db):
    for d in (11, 12, 13):
        db.add(
            DailyActivity(
                user_id=OWNER_ID, day=date(2026, 12, d), exercises_done=20, goal=20, goal_met=True
            )
        )
    db.commit()


LATE = datetime(2026, 12, 14, 19, 30, tzinfo=UTC)  # 21:30 in Cairo, past the 21:00 streak hour


def test_streak_at_risk_goes_out_once_after_the_daily_reminder(db):
    _streak_of_three(db)
    db.add(
        AppSettings(
            user_id=OWNER_ID, daily_goal=20, timezone="Africa/Cairo", streak_reminder_hour=21
        )
    )
    db.commit()
    send = FakeSend()
    first = send_reminders(db, get_settings(), AFTER, send)  # 19:30: daily only
    assert (first.sent, first.streak_sent) == (1, 0)
    second = send_reminders(db, get_settings(), LATE, send)  # 21:30: streak warning
    assert (second.sent, second.streak_sent) == (0, 1)
    assert "3-day streak" in json.loads(send.calls[1]["data"])["body"]
    third = send_reminders(db, get_settings(), LATE, send)
    assert (third.sent, third.streak_sent, len(send.calls)) == (0, 0, 2)


def test_no_streak_warning_when_the_goal_is_met_or_there_is_no_streak(db):
    db.add(
        AppSettings(
            user_id=OWNER_ID, daily_goal=20, timezone="Africa/Cairo", streak_reminder_hour=21
        )
    )
    db.commit()
    send = FakeSend()
    # No streak: the daily reminder goes, the streak warning does not.
    run = send_reminders(db, get_settings(), LATE, send)
    assert (run.sent, run.streak_sent) == (1, 0)


def test_one_run_never_sends_both_reminders(db):
    _streak_of_three(db)
    db.add(
        AppSettings(
            user_id=OWNER_ID, daily_goal=20, timezone="Africa/Cairo", streak_reminder_hour=19
        )
    )
    db.commit()
    send = FakeSend()
    run = send_reminders(db, get_settings(), AFTER, send)
    assert (run.sent, run.streak_sent, len(send.calls)) == (1, 0, 1)


def test_removes_expired_subscriptions(db):
    run = send_reminders(db, get_settings(), AFTER, FakeSend(status=410))
    assert run.removed_expired == 1
    assert db.scalar(select(PushSubscription)) is None


def test_other_failures_are_kept_for_retry(db):
    run = send_reminders(db, get_settings(), AFTER, FakeSend(status=500))
    assert run.failed == 1
    assert db.scalar(select(PushSubscription)).last_sent_on is None


def test_unsubscribe(client, db):
    assert (
        client.post("/api/push/unsubscribe", json={"endpoint": SUB["endpoint"]}).status_code == 204
    )
    assert db.scalar(select(PushSubscription)) is None


def _subscriber_keys() -> dict:
    """A real browser-style key pair, so pywebpush can encrypt for it."""
    import base64

    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    pub = (
        ec.generate_private_key(ec.SECP256R1())
        .public_key()
        .public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    )
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
    return {"p256dh": b64(pub), "auth": b64(b"0123456789abcdef")}


@pytest.mark.parametrize(
    "subject",
    ["mailto:me@example.com", "me@example.com", "https://github.com/YShimy/language_learning_app"],
)
def test_real_vapid_signing_accepts_configured_subject(monkeypatch, db, subject):
    """Regression: the fake sender skipped VAPID signing, so a VAPID_SUBJECT that
    py_vapid rejects (an https URL with a path) only failed in production (HTTP 500)."""
    from pywebpush import webpush

    monkeypatch.setenv("VAPID_SUBJECT", subject)
    get_settings.cache_clear()
    try:
        settings = get_settings()
        sub = db.scalars(select(PushSubscription)).one()
        keys = _subscriber_keys()
        sub.p256dh, sub.auth = keys["p256dh"], keys["auth"]
        curls = []
        # curl=True signs and encrypts for real, then returns the request instead of sending it.
        send = lambda **kw: curls.append(webpush(curl=True, **kw))  # noqa: E731
        assert send_reminders(db, settings, AFTER, send).sent == 1
        assert "authorization: vapid t=" in curls[0].lower()
    finally:
        get_settings.cache_clear()


def test_each_user_is_reminded_by_their_own_goal(db):
    """The owner met today's goal, Anna did not: only Anna hears from us."""
    db.add(User(id=2, username="anna"))
    db.flush()
    db.add(DailyActivity(user_id=OWNER_ID, day=date(2026, 12, 14), exercises_done=20, goal=20,
                         goal_met=True))  # fmt: skip
    db.add(DailyActivity(user_id=2, day=date(2026, 12, 14), exercises_done=8, goal=20,
                         goal_met=False))  # fmt: skip
    db.add(PushSubscription(user_id=2, endpoint="https://push.example/anna", p256dh="k", auth="a",
                            timezone="Africa/Cairo", reminder_hour=19))  # fmt: skip
    db.commit()
    send = FakeSend()
    run = send_reminders(db, get_settings(), AFTER, send)
    assert (run.sent, run.skipped_studied) == (1, 1)
    assert send.calls[0]["subscription_info"]["endpoint"] == "https://push.example/anna"
    assert "12 more" in json.loads(send.calls[0]["data"])["body"]
