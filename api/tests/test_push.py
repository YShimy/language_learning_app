from datetime import UTC, date, datetime

import pytest
from pywebpush import WebPushException
from requests import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.models import PushSubscription, ReviewLog
from app.push import send_reminders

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


def test_skips_when_already_studied_today(db):
    db.add(
        ReviewLog(
            item_kind="word",
            item_id=1,
            grade=4,
            interval_before=0,
            interval_after=1,
            reviewed_at=datetime(2026, 12, 14, 8, 0, tzinfo=UTC),
        )
    )
    db.commit()
    send = FakeSend()
    run = send_reminders(db, get_settings(), AFTER, send)
    assert (run.sent, run.skipped_studied, len(send.calls)) == (0, 1, 0)
    assert db.scalar(select(PushSubscription)).last_sent_on == date(2026, 12, 14)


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
