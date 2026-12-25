from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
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
    starred: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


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
    # The grammar chapter that explains this mistake, if one is linked.
    chapter_id: Mapped[int | None] = mapped_column(
        ForeignKey("grammar_chapters.id", ondelete="SET NULL")
    )


class ReviewLog(Base):
    """One row per answer. Not needed by SM-2 itself, but it is the data a
    later algorithm (FSRS) or a progress chart would need, and it can't be
    reconstructed after the fact."""

    __tablename__ = "review_log"
    __table_args__ = (
        CheckConstraint("grade BETWEEN 0 AND 5", name="grade_range"),
        CheckConstraint("item_kind IN ('word', 'mistake', 'drill')", name="item_kind_valid"),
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
    last_streak_sent_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AppSettings(Base):
    """The single user's preferences. One row, id = 1, created on first use."""

    __tablename__ = "app_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("daily_goal BETWEEN 1 AND 500", name="goal_range"),
        CheckConstraint("streak_reminder_hour BETWEEN 0 AND 23", name="streak_hour_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    daily_goal: Mapped[int] = mapped_column(Integer, default=20, server_default="20")
    # IANA name; "today" for the goal and streak is the day in this zone.
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", server_default="UTC")
    streak_reminder_hour: Mapped[int] = mapped_column(Integer, default=21, server_default="21")


class DailyActivity(Base):
    """Answers given on one local day, and whether that day's goal was met."""

    __tablename__ = "daily_activity"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    exercises_done: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    goal: Mapped[int] = mapped_column(Integer)
    goal_met: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class GrammarChapter(Base):
    """One grammar lesson. Written by the Claude project through the connector,
    stored as typed blocks so the app can render it without parsing markup."""

    __tablename__ = "grammar_chapters"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    lesson: Mapped[int | None] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    when_to_use: Mapped[str] = mapped_column(Text)
    blocks: Mapped[list] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DrillTopic(Base):
    """One grammar topic to practise, e.g. "The accusative": a short rule and a
    fixed set of exercises (``drills``)."""

    __tablename__ = "drill_topics"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    # The lesson by which all of this grammar has been taught. Mixed practice
    # leaves a topic out until that lesson is learned.
    lesson: Mapped[int | None] = mapped_column(Integer, index=True)
    # Grammar chapter to read; null = the chapter of the same lesson, if any.
    chapter_slug: Mapped[str | None] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    blocks: Mapped[list] = mapped_column(JSONB)  # the rule in brief, as grammar-chapter blocks


class Drill(SrsMixin, Base):
    """One grammar exercise. It has an SM-2 schedule, which decides what a
    practice round picks, but it never joins the daily due reviews."""

    __tablename__ = "drills"

    id: Mapped[int] = mapped_column(primary_key=True)
    topic_id: Mapped[int] = mapped_column(
        ForeignKey("drill_topics.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)  # easy to hard within the topic
    content: Mapped[dict] = mapped_column(JSONB)  # a DrillIn


class Unit(Base):
    """One lesson of the course plan (position = lesson number), with its new
    words staged in unit_words until the learner learns it."""

    __tablename__ = "units"
    __table_args__ = (
        CheckConstraint("learned_via IN ('app', 'claude')", name="learned_via_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(Integer, unique=True)
    title: Mapped[str] = mapped_column(String(200))
    chapter_slug: Mapped[str | None] = mapped_column(String(80))
    learned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    learned_via: Mapped[str | None] = mapped_column(String(16))
    level: Mapped[str | None] = mapped_column(String(16))  # e.g. "A1.1"; null = not in the syllabus
    unit_number: Mapped[int | None] = mapped_column(Integer)
    unit_title: Mapped[str | None] = mapped_column(String(200))
    grammar: Mapped[str | None] = mapped_column(Text)
    goals: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16), default="lesson", server_default="lesson")
    # Checkpoints and the assessment revise a range of lessons instead of teaching words.
    review_from: Mapped[int | None] = mapped_column(Integer)
    review_to: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UnitWord(Base):
    __tablename__ = "unit_words"

    id: Mapped[int] = mapped_column(primary_key=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("units.id", ondelete="CASCADE"), index=True)
    payload: Mapped[dict] = mapped_column(JSONB)


class TalkContentMixin:
    """A conversation exercise tied to a lesson. It has no review schedule: it is
    opened by choice and never joins the daily session."""

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    lesson: Mapped[int] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[dict] = mapped_column(JSONB)  # the rest of the MissionIn or DialogueIn
    times_done: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Mission(TalkContentMixin, Base):
    """A role-play the learner does with Claude in voice mode."""

    __tablename__ = "missions"

    goals_reached: Mapped[int | None] = mapped_column(Integer)  # null = marked done by hand
    feedback: Mapped[str | None] = mapped_column(Text)


class Dialogue(TalkContentMixin, Base):
    """A two-person conversation to listen to, with questions."""

    __tablename__ = "dialogues"

    last_correct: Mapped[int | None] = mapped_column(Integer)


class AloudAnswer(Base):
    """The learner's latest self-rating of one say-it-aloud sentence. Kept apart
    from the word's own SM-2 state, so the drill never moves a daily review."""

    __tablename__ = "aloud_answers"
    __table_args__ = (
        CheckConstraint("item_kind IN ('word', 'drill')", name="aloud_kind_valid"),
        CheckConstraint("rating IN ('said', 'almost', 'missed')", name="aloud_rating_valid"),
    )

    item_kind: Mapped[str] = mapped_column(String(10), primary_key=True)
    item_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    rating: Mapped[str] = mapped_column(String(8))
    streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class TtsClip(Base):
    """A spoken clip from the natural voice, kept so that each sentence is
    synthesised (and paid for) once. Keyed by a hash of voice, rate and text."""

    __tablename__ = "tts_clips"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    voice: Mapped[str] = mapped_column(String(80))
    rate: Mapped[float] = mapped_column(Float)
    # False when the voice ignored the rate: the app then slows playback itself.
    rate_applied: Mapped[bool] = mapped_column(Boolean)
    chars: Mapped[int] = mapped_column(Integer)
    audio: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
