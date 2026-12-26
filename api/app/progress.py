"""Daily goal and streak.

The streak is computed from the history of days whose goal was met, not stored
as a counter, so it can't drift and the rules are testable with plain dates.

Rules:
- A day counts when the goal was met. Today is still open: it adds one when
  met, and never breaks the streak while it is not.
- A missed day breaks the streak unless a freeze is banked, in which case one
  freeze is used automatically and the streak survives (the day adds nothing).
- A freeze is earned every 7th day of a streak, and at most MAX_FREEZES are kept.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import AppSettings, DailyActivity

FREEZE_EVERY = 7
MAX_FREEZES = 2


@dataclass(frozen=True)
class Streak:
    current: int
    best: int
    freezes: int  # banked, available for the next missed day
    frozen_days: frozenset[date]  # past days a freeze was used on
    met_today: bool


def compute_streak(met_days: Collection[date], today: date) -> Streak:
    met = set(met_days)
    if not met:
        return Streak(0, 0, 0, frozenset(), False)

    streak = best = banked = 0
    frozen: set[date] = set()

    def add_day() -> None:
        nonlocal streak, best, banked
        streak += 1
        best = max(best, streak)
        if streak % FREEZE_EVERY == 0:
            banked = min(MAX_FREEZES, banked + 1)

    day = min(met)
    while day < today:  # days that are over
        if day in met:
            add_day()
        elif streak > 0 and banked > 0:
            banked -= 1
            frozen.add(day)
        else:
            streak = 0
        day += timedelta(days=1)
    if today in met:
        add_day()
    return Streak(streak, best, banked, frozenset(frozen), today in met)


# --- Database ---------------------------------------------------------------------


def get_settings_row(db: Session, user_id: int) -> AppSettings:
    row = db.get(AppSettings, user_id)
    if row is None:
        # Two first requests can race (the app loads several things at once).
        db.execute(insert(AppSettings).values(user_id=user_id).on_conflict_do_nothing())
        row = db.get_one(AppSettings, user_id)
    return row


def local_today(settings: AppSettings, now: datetime) -> date:
    return now.astimezone(ZoneInfo(settings.timezone)).date()


def record(db: Session, user_id: int, answers: int, now: datetime) -> None:
    """Add answered items to today's tally and re-check the goal. Caller commits."""
    if answers <= 0:
        return
    settings = get_settings_row(db, user_id)
    today = local_today(settings, now)
    row = db.get(DailyActivity, {"user_id": user_id, "day": today})
    if row is None:
        row = DailyActivity(
            user_id=user_id, day=today, exercises_done=0, goal=settings.daily_goal, goal_met=False
        )
        db.add(row)
    row.exercises_done += answers
    row.goal = settings.daily_goal
    row.goal_met = row.exercises_done >= row.goal


def set_goal(db: Session, user_id: int, goal: int, now: datetime) -> None:
    """Change the goal. Today is re-judged against it; past days keep theirs."""
    settings = get_settings_row(db, user_id)
    settings.daily_goal = goal
    row = db.get(DailyActivity, {"user_id": user_id, "day": local_today(settings, now)})
    if row is not None:
        row.goal = goal
        row.goal_met = row.exercises_done >= goal


def snapshot(db: Session, user_id: int, now: datetime) -> dict:
    settings = get_settings_row(db, user_id)
    today = local_today(settings, now)
    activity = select(DailyActivity).where(DailyActivity.user_id == user_id)
    rows = {r.day: r for r in db.scalars(activity)}
    streak = compute_streak({d for d, r in rows.items() if r.goal_met}, today)
    today_row = rows.get(today)
    week = []
    for back in range(6, -1, -1):
        day = today - timedelta(days=back)
        row = rows.get(day)
        week.append(
            {
                "day": day.isoformat(),
                "done": row.exercises_done if row else 0,
                "met": bool(row and row.goal_met),
                "frozen": day in streak.frozen_days,
            }
        )
    return {
        "today": {
            "done": today_row.exercises_done if today_row else 0,
            "goal": settings.daily_goal,
            "met": streak.met_today,
        },
        "streak": streak.current,
        "best_streak": streak.best,
        "freezes": streak.freezes,
        "week": week,
        "timezone": settings.timezone,
        "streak_reminder_hour": settings.streak_reminder_hour,
    }
