from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class SrsMixin:
    """SM-2 state. Every reviewable item carries its own schedule."""

    ease: Mapped[float] = mapped_column(Float, default=2.5, server_default="2.5")
    interval_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    repetitions: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Word(SrsMixin, Base):
    __tablename__ = "words"
    __table_args__ = (
        CheckConstraint(
            "pos IN ('noun', 'verb', 'adj', 'adv', 'pron', 'num', 'phrase', 'other')",
            name="pos_valid",
        ),
        # NULLS NOT DISTINCT: "fahren" (no article) can exist only once too.
        UniqueConstraint("language_code", "article", "lemma", postgresql_nulls_not_distinct=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    language_code: Mapped[str] = mapped_column(String(8), default="de")
    article: Mapped[str | None] = mapped_column(String(8))
    lemma: Mapped[str] = mapped_column(String(200))
    plural: Mapped[str | None] = mapped_column(String(200))
    translation: Mapped[str] = mapped_column(String(300))
    example: Mapped[str | None] = mapped_column(Text)
    example_translation: Mapped[str | None] = mapped_column(Text)
    # The exact form in `example` to blank out for fill-in exercises.
    cloze: Mapped[str | None] = mapped_column(String(200))
    pos: Mapped[str | None] = mapped_column(String(16))
    topic: Mapped[str | None] = mapped_column(String(100))


class Mistake(SrsMixin, Base):
    __tablename__ = "mistakes"
    __table_args__ = (UniqueConstraint("language_code", "wrong", "correct"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    language_code: Mapped[str] = mapped_column(String(8), default="de")
    wrong: Mapped[str] = mapped_column(Text)
    correct: Mapped[str] = mapped_column(Text)
    rule: Mapped[str | None] = mapped_column(Text)
    # How often this exact mistake was imported. Feeds "weak spots" later.
    times_seen: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class ReviewLog(Base):
    """One row per answer. Not needed by SM-2 itself, but it is the data a
    later algorithm (FSRS) or a progress chart would need, and it can't be
    reconstructed after the fact."""

    __tablename__ = "review_log"
    __table_args__ = (
        CheckConstraint("grade BETWEEN 0 AND 5", name="grade_range"),
        CheckConstraint("item_kind IN ('word', 'mistake')", name="item_kind_valid"),
        CheckConstraint("outcome IN ('correct', 'near', 'wrong')", name="outcome_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    item_kind: Mapped[str] = mapped_column(String(10))
    item_id: Mapped[int] = mapped_column(Integer)
    grade: Mapped[int] = mapped_column(Integer)
    interval_before: Mapped[int] = mapped_column(Integer)
    interval_after: Mapped[int] = mapped_column(Integer)
    # Set by the exercise engine; null for plain flashcard grades.
    exercise_type: Mapped[str | None] = mapped_column(String(24))
    outcome: Mapped[str | None] = mapped_column(String(8))
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PushSubscription(Base):
    """A browser's Web Push endpoint, with when its owner wants the reminder."""

    __tablename__ = "push_subscriptions"
    __table_args__ = (CheckConstraint("reminder_hour BETWEEN 0 AND 23", name="hour_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    # IANA name from the browser (e.g. "Africa/Cairo"), so "today" and the
    # reminder hour mean the user's local day, not UTC.
    timezone: Mapped[str] = mapped_column(String(64))
    reminder_hour: Mapped[int] = mapped_column(Integer)
    last_sent_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
