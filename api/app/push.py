"""Daily study reminder over Web Push.

Something outside the app (a GitHub Actions schedule, or any cron) calls
POST /api/push/send-reminders every hour. For each subscription, a reminder
goes out once per local day, at or after the chosen hour, unless the user
has already reviewed something today. Hourly-and-idempotent instead of
"exactly at 19:00" because free schedulers run late, and a late run must
still send, and a repeated run must not send twice.
"""

import json
import logging
from datetime import datetime, timedelta
from itertools import groupby
from zoneinfo import ZoneInfo

from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import progress, service
from app.config import Settings
from app.models import PushSubscription
from app.schemas import ReminderRun

log = logging.getLogger("api.push")


def _deliver(db: Session, sub: PushSubscription, settings: Settings, send, payload: dict) -> str:
    """Send one push. Returns "sent", "removed" (subscription is dead and deleted) or "failed"."""
    try:
        send(
            subscription_info={
                "endpoint": sub.endpoint,
                "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
            },
            data=json.dumps(payload),
            vapid_private_key=settings.vapid_private_key,
            vapid_claims={"sub": settings.vapid_subject},
            ttl=int(timedelta(hours=12).total_seconds()),
            timeout=10,
        )
    except WebPushException as exc:
        status = exc.response.status_code if exc.response is not None else None
        if status in (404, 410):
            # The browser dropped this subscription; it will never work again.
            db.delete(sub)
            return "removed"
        log.warning("push failed with status %s", status)
        return "failed"
    return "sent"


def send_reminders(db: Session, settings: Settings, now: datetime, send=webpush) -> ReminderRun:
    """Two reminders a day at most, each at most once per local day:

    - the daily one, at the subscription's chosen hour, if today's goal is not met;
    - "streak at risk", at the app's streak-reminder hour, if there is a streak
      to lose and the goal is still not met (skipped when the daily one went out
      in the same run, so one run never sends two).

    Each user's goal, streak and due count decide only their own reminders.
    """
    run = ReminderRun()
    stmt = select(PushSubscription).order_by(PushSubscription.user_id, PushSubscription.id)
    for user_id, subs in groupby(db.scalars(stmt).all(), key=lambda s: s.user_id):
        _remind_user(db, user_id, list(subs), settings, now, send, run)
        # Per user, so a crash later in the run can't make the next one repeat these.
        db.commit()
    return run


def _remind_user(
    db: Session,
    user_id: int,
    subs: list[PushSubscription],
    settings: Settings,
    now: datetime,
    send,
    run: ReminderRun,
) -> None:
    snap = progress.snapshot(db, user_id, now)
    met, done, goal = snap["today"]["met"], snap["today"]["done"], snap["today"]["goal"]
    streak, streak_hour = snap["streak"], snap["streak_reminder_hour"]
    due = service.stats(db, user_id).due_now
    remaining = max(goal - done, 0)

    for sub in subs:
        local = now.astimezone(ZoneInfo(sub.timezone))
        today = local.date()
        sent_now = False

        if sub.last_sent_on == today or local.hour < sub.reminder_hour:
            run.not_yet += 1
        elif met:
            sub.last_sent_on = today  # goal reached: nothing more to remind about today
            run.skipped_studied += 1
        else:
            body = f"{due} due. {remaining} more answers to reach today's goal."
            if not due:
                body = f"{remaining} more answers to reach today's goal."
            outcome = _deliver(
                db,
                sub,
                settings,
                send,
                {"title": "Zeit für Deutsch!", "body": body, "url": "/#/review"},
            )
            if outcome == "removed":
                run.removed_expired += 1
                continue
            if outcome == "failed":
                run.failed += 1
                continue
            sub.last_sent_on = today
            run.sent += 1
            sent_now = True

        if sub.last_streak_sent_on != today and local.hour >= streak_hour:
            if met or streak == 0:
                sub.last_streak_sent_on = today  # nothing to protect, or already safe
            elif not sent_now:
                body = (
                    f"Your {streak}-day streak ends tonight. {remaining} more answers to keep it."
                )
                outcome = _deliver(
                    db, sub, settings, send,
                    {"title": "Keep your streak!", "body": body, "url": "/#/review"},
                )  # fmt: skip
                if outcome == "removed":
                    run.removed_expired += 1
                elif outcome == "failed":
                    run.failed += 1
                else:
                    sub.last_streak_sent_on = today
                    run.streak_sent += 1


def _generate_keys() -> None:
    """Print a new VAPID key pair in the format the env vars expect."""
    import base64

    from cryptography.hazmat.primitives import serialization
    from py_vapid import Vapid02

    v = Vapid02()
    v.generate_keys()
    raw_pub = v.public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    raw_priv = v.private_key.private_numbers().private_value.to_bytes(32, "big")
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
    print(f"VAPID_PUBLIC_KEY={b64(raw_pub)}")
    print(f"VAPID_PRIVATE_KEY={b64(raw_priv)}")


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--generate-keys"]:
        _generate_keys()
    else:
        sys.exit("usage: python -m app.push --generate-keys")
