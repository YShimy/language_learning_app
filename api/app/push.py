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
from zoneinfo import ZoneInfo

from pywebpush import WebPushException, webpush
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import service
from app.config import Settings
from app.models import PushSubscription, ReviewLog
from app.schemas import ReminderRun

log = logging.getLogger("api.push")


def reviewed_since(db: Session, since: datetime) -> bool:
    count = db.scalar(select(func.count()).where(ReviewLog.reviewed_at >= since))
    return bool(count)


def send_reminders(db: Session, settings: Settings, now: datetime, send=webpush) -> ReminderRun:
    run = ReminderRun()
    due = service.stats(db).due_now
    for sub in db.scalars(select(PushSubscription)).all():
        local = now.astimezone(ZoneInfo(sub.timezone))
        today = local.date()
        if sub.last_sent_on == today or local.hour < sub.reminder_hour:
            run.not_yet += 1
            continue
        midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
        if reviewed_since(db, midnight):
            sub.last_sent_on = today  # studied: nothing more to send today
            run.skipped_studied += 1
            continue

        body = f"{due} cards are due." if due else "Time for today's lesson."
        payload = json.dumps({"title": "Zeit für Deutsch!", "body": body, "url": "/#/review"})
        try:
            send(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=payload,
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
                run.removed_expired += 1
            else:
                log.warning("push failed with status %s", status)
                run.failed += 1
            continue
        sub.last_sent_on = today
        run.sent += 1
    db.commit()
    return run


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
