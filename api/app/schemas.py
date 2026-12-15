import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ItemKind = Literal["word", "mistake"]
Pos = Literal["noun", "verb", "adj", "adv", "pron", "num", "phrase", "other"]


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class WordIn(BaseModel):
    article: Literal["der", "die", "das"] | None = None
    lemma: str = Field(min_length=1, max_length=200)
    plural: str | None = Field(default=None, max_length=200)
    translation: str = Field(min_length=1, max_length=300)
    example: str | None = None
    example_translation: str | None = None
    # Exact form in `example` to blank out for fill-in exercises (fährt, not fahren).
    cloze: str | None = Field(default=None, max_length=200)
    pos: Pos | None = None
    topic: str | None = Field(default=None, max_length=100)
    # First review for a new word. Lets a backfill spread old vocabulary over
    # several days instead of making it all due at once. Ignored for a word
    # that already exists, so its schedule is never reset.
    due_at: datetime | None = None

    _strip = field_validator(
        "plural", "example", "example_translation", "cloze", "topic", mode="before"
    )(_blank_to_none)

    @field_validator("lemma", "translation")
    @classmethod
    def strip(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def cloze_is_in_example(self):
        # Checked on import, so a bad sentence fails there instead of showing
        # up later as an exercise with nothing to blank out.
        if self.cloze:
            if not self.example:
                raise ValueError("cloze needs an example sentence")
            if not re.search(rf"(?<!\w){re.escape(self.cloze)}(?!\w)", self.example):
                raise ValueError(f"cloze {self.cloze!r} is not a whole word in the example")
        return self


class MistakeIn(BaseModel):
    wrong: str = Field(min_length=1)
    correct: str = Field(min_length=1)
    rule: str | None = None
    due_at: datetime | None = None  # as for WordIn: new mistakes only

    _strip = field_validator("rule", mode="before")(_blank_to_none)


class ImportIn(BaseModel):
    language_code: str = Field(default="de", pattern=r"^[a-z]{2,3}$")
    words: list[WordIn] = Field(default_factory=list, max_length=1000)
    mistakes: list[MistakeIn] = Field(default_factory=list, max_length=1000)
    # A backfill of past lessons can be re-run safely: a mistake already in
    # the log is left alone instead of being counted as made again.
    backfill: bool = False


class SkippedLine(BaseModel):
    line: str
    reason: str


class ImportResult(BaseModel):
    words_created: int = 0
    words_updated: int = 0
    mistakes_created: int = 0
    mistakes_seen_again: int = 0
    mistakes_unchanged: int = 0
    skipped: list[SkippedLine] = Field(default_factory=list)


class WordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    article: str | None
    lemma: str
    plural: str | None
    translation: str
    example: str | None
    example_translation: str | None
    cloze: str | None
    pos: str | None
    topic: str | None


class VocabOut(WordOut):
    """A word as the vocab book shows it: with how well it is known."""

    starred: bool
    strength: Literal["new", "learning", "strong"]
    lapses: int  # failed answers in the last 60 days
    difficult: bool


class StarIn(BaseModel):
    starred: bool


class MistakeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    wrong: str
    correct: str
    rule: str | None
    times_seen: int


class ReviewCard(BaseModel):
    kind: ItemKind
    id: int
    front: str
    back: str
    note: str | None = None


class GradeIn(BaseModel):
    # 0-2 = failed, 3 = hard, 4 = good, 5 = easy (SM-2 scale).
    grade: int = Field(ge=0, le=5)


class GradeOut(BaseModel):
    kind: ItemKind
    id: int
    interval_days: int
    ease: float
    due_at: str


class Stats(BaseModel):
    due_now: int
    words: int
    mistakes: int


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=200)
    auth: str = Field(min_length=1, max_length=100)


def check_timezone(tz: str) -> str:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    try:
        ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(f"unknown time zone {tz!r}") from exc
    return tz


class PushSubscriptionIn(BaseModel):
    """The browser's PushSubscription.toJSON(), plus the reminder settings."""

    endpoint: str = Field(pattern=r"^https://", max_length=2000)
    keys: PushKeys
    timezone: str = Field(min_length=1, max_length=64)
    reminder_hour: int = Field(ge=0, le=23)

    _known_timezone = field_validator("timezone")(check_timezone)


class EndpointIn(BaseModel):
    endpoint: str


class ReminderRun(BaseModel):
    sent: int = 0
    streak_sent: int = 0
    skipped_studied: int = 0
    not_yet: int = 0
    removed_expired: int = 0
    failed: int = 0


# --- Exercise sessions --------------------------------------------------------

ExerciseType = Literal[
    "choose_de_en",  # German shown, pick the English
    "choose_en_de",  # English shown, pick the German
    "listen_choose",  # hear the German, pick the English
    "listen_type",  # hear the German, type it
    "pick_article",  # der / die / das
    "fill_choose",  # sentence with a gap, pick the word
    "fill_type",  # sentence with a gap, type the word
    "type_german",  # English shown, type the German
    "reorder",  # tap the words of a sentence into order
    "match_pairs",  # match German to English
    "fix_choose",  # which of two sentences is correct
    "fix_type",  # type the corrected sentence
]
Outcome = Literal["correct", "near", "wrong"]


class ItemRef(BaseModel):
    kind: ItemKind
    id: int


class Pair(BaseModel):
    item: ItemRef
    left: str  # German
    right: str  # English


class Exercise(BaseModel):
    type: ExerciseType
    items: list[ItemRef]  # everything this exercise grades (several for match_pairs)
    production: bool  # typed or built, not just recognised: counts as a stronger answer
    prompt: str
    audio: str | None = None  # German text to read aloud
    options: list[str] = Field(default_factory=list)
    answer: str = ""  # the correct option, or the expected typed text
    accept: list[str] = Field(default_factory=list)  # other accepted typed answers
    pairs: list[Pair] = Field(default_factory=list)
    tiles: list[str] = Field(default_factory=list)
    hint: str | None = None
    explanation: str | None = None


class SessionOut(BaseModel):
    exercises: list[Exercise]
    due_total: int  # cards due now, including ones beyond this session's limit


class ResultIn(BaseModel):
    kind: ItemKind
    id: int
    exercise_type: ExerciseType
    outcome: Outcome  # from the FIRST attempt at this item in the session
    production: bool = False


class ResultsIn(BaseModel):
    results: list[ResultIn] = Field(max_length=200)


class TodayOut(BaseModel):
    done: int
    goal: int
    met: bool


class WeekDay(BaseModel):
    day: str
    done: int
    met: bool
    frozen: bool


class ProgressOut(BaseModel):
    today: TodayOut
    streak: int
    best_streak: int
    freezes: int
    week: list[WeekDay]
    timezone: str
    streak_reminder_hour: int
    due_now: int


class SettingsIn(BaseModel):
    daily_goal: int | None = Field(default=None, ge=1, le=500)
    timezone: str | None = Field(default=None, max_length=64)
    streak_reminder_hour: int | None = Field(default=None, ge=0, le=23)

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, tz: str | None) -> str | None:
        return None if tz is None else check_timezone(tz)


class ResultsOut(BaseModel):
    graded: int
    missing: int
    progress: ProgressOut
