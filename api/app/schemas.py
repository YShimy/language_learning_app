import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ItemKind = Literal["word", "mistake"]
GradedKind = Literal["word", "mistake", "drill"]  # what an exercise can grade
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
    # Slug of the grammar chapter that explains this mistake. An unknown slug
    # is reported as a warning; it never fails the save.
    chapter: str | None = Field(default=None, max_length=80)
    due_at: datetime | None = None  # as for WordIn: new mistakes only

    _strip = field_validator("rule", "chapter", mode="before")(_blank_to_none)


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
    warnings: list[str] = Field(default_factory=list)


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
    chapter_id: int | None = None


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
    "translate",  # English sentence shown, type the German sentence
]
Outcome = Literal["correct", "near", "wrong"]


class ItemRef(BaseModel):
    kind: GradedKind
    id: int


class Pair(BaseModel):
    item: ItemRef
    left: str  # German
    right: str  # English


class ChapterRef(BaseModel):
    slug: str
    title: str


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
    # Reorder: the sentence's final punctuation, shown fixed after the tiles so
    # the learner can tell a statement from a question and where it ends.
    ending: str | None = None
    hint: str | None = None
    explanation: str | None = None
    chapter: ChapterRef | None = None  # the grammar chapter behind a mistake


class SessionOut(BaseModel):
    exercises: list[Exercise]
    due_total: int  # cards due now, including ones beyond this session's limit


class ResultIn(BaseModel):
    kind: GradedKind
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


# --- Grammar chapters -----------------------------------------------------------
#
# A chapter is a list of typed blocks, never markup: the app draws each block
# with its own code, and text only ever reaches the page as text. Strict
# validation so the Claude project that writes chapters gets errors it can fix.

Case = Literal["nom", "akk", "dat", "gen"]


class DecisionStep(BaseModel):
    ask: str = Field(min_length=1, max_length=300)  # the question to ask about the sentence
    answer: str = Field(min_length=1, max_length=300)  # what to conclude
    case: Case | None = None  # colours the answer
    example: str | None = Field(default=None, max_length=300)


class DecisionBlock(BaseModel):
    """ "How do I know when to use it": questions to ask, in order."""

    type: Literal["decision"]
    title: str | None = Field(default=None, max_length=200)
    steps: list[DecisionStep] = Field(min_length=1, max_length=12)


class RuleBlock(BaseModel):
    type: Literal["rule"]
    title: str | None = Field(default=None, max_length=200)
    text: str = Field(min_length=1, max_length=2000)  # plain text; a blank line starts a paragraph


class TableBlock(BaseModel):
    type: Literal["table"]
    title: str | None = Field(default=None, max_length=200)
    columns: list[str] = Field(min_length=2, max_length=6)
    # Optional case per column, to colour its header. Same length as columns.
    column_cases: list[Case | None] | None = None
    rows: list[list[str]] = Field(min_length=1, max_length=20)
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def rectangular(self):
        for i, row in enumerate(self.rows, start=1):
            if len(row) != len(self.columns):
                raise ValueError(
                    f"table row {i} has {len(row)} cells but there are {len(self.columns)} columns"
                )
        if self.column_cases is not None and len(self.column_cases) != len(self.columns):
            raise ValueError("column_cases must have one entry per column")
        return self


class CueBlock(BaseModel):
    type: Literal["cue"]
    kind: Literal["mnemonic", "warning", "tip"]
    text: str = Field(min_length=1, max_length=500)


class ExampleBlock(BaseModel):
    type: Literal["example"]
    de: str = Field(min_length=1, max_length=300)
    en: str = Field(min_length=1, max_length=300)
    # The part of `de` to colour (an ending, an article, a whole word).
    highlight: str | None = Field(default=None, max_length=60)

    @model_validator(mode="after")
    def highlight_is_in_sentence(self):
        if self.highlight and self.highlight not in self.de:
            raise ValueError(f"highlight {self.highlight!r} does not appear in {self.de!r}")
        return self


Block = Annotated[
    DecisionBlock | RuleBlock | TableBlock | CueBlock | ExampleBlock, Field(discriminator="type")
]


class ChapterIn(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", min_length=3, max_length=80)
    # Course lesson number: ties the chapter to the "Lesson N: ..." words.
    lesson: int | None = Field(default=None, ge=1, le=200)
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=400)  # one line for the table of contents
    # One short paragraph answering "when do I use this?". Required: it is the point.
    when_to_use: str = Field(min_length=20, max_length=1000)
    blocks: list[Block] = Field(min_length=1, max_length=60)

    @model_validator(mode="after")
    def has_examples(self):
        if not any(b.type == "example" for b in self.blocks):
            raise ValueError("a chapter needs at least one example block")
        return self


class ChapterSummary(BaseModel):
    slug: str
    lesson: int | None
    title: str
    summary: str
    examples: int
    mistakes: int


class ChapterOut(BaseModel):
    slug: str
    lesson: int | None
    title: str
    summary: str
    when_to_use: str
    blocks: list[dict]
    mistakes: list[MistakeOut]


class ChapterSaved(BaseModel):
    slug: str
    created: bool
    blocks: int
    linked_mistakes: int


# --- Grammar practice -----------------------------------------------------------

GAP = "___"


class DrillIn(BaseModel):
    """One grammar exercise. The answer is judged strictly, so list every other
    correct answer in `accept`."""

    type: Literal["fill_choose", "fill_type", "reorder", "fix_type", "translate"]
    # fill_*: the German sentence with ___ for the gap, and for fill_type a cue
    # after it, e.g. "Er ___ (fahren) nach Berlin." fix_type: the wrong German
    # sentence. reorder and translate: the English sentence.
    prompt: str = Field(min_length=1, max_length=300)
    # The missing word, or the whole correct German sentence.
    answer: str = Field(min_length=1, max_length=300)
    accept: list[str] = Field(default_factory=list, max_length=12)
    options: list[str] = Field(default_factory=list, max_length=5)  # fill_choose, answer included
    translation: str | None = Field(default=None, max_length=300)  # English, for German prompts
    explanation: str = Field(min_length=1, max_length=300)  # one line: why this is right

    @model_validator(mode="after")
    def consistent(self):
        if self.type.startswith("fill_") and self.prompt.count(GAP) != 1:
            raise ValueError(f"{self.type} needs exactly one {GAP} in the prompt")
        if self.type == "fill_choose":
            if len(self.options) < 2 or len(set(self.options)) != len(self.options):
                raise ValueError("fill_choose needs at least two different options")
            if self.options.count(self.answer) != 1:
                raise ValueError(f"the answer {self.answer!r} must be one of the options")
        elif self.options:
            raise ValueError(f"{self.type} takes no options")
        if self.type == "fix_type" and self.answer == self.prompt:
            raise ValueError("fix_type needs a wrong sentence in the prompt")
        if self.type == "reorder" and len(self.answer.split()) < 3:
            raise ValueError("reorder needs a sentence of at least three words")
        return self


class DrillTopicIn(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", min_length=3, max_length=80)
    # The lesson by which all of this grammar has been taught.
    lesson: int | None = Field(default=None, ge=1, le=200)
    chapter: str | None = Field(default=None, max_length=80)  # slug of the chapter to read
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=400)
    blocks: list[Block] = Field(min_length=1, max_length=8)  # the rule in brief
    drills: list[DrillIn] = Field(min_length=6, max_length=40)  # easy to hard

    @field_validator("slug")
    @classmethod
    def not_reserved(cls, slug: str) -> str:
        if slug == "mixed":
            raise ValueError('"mixed" is reserved for mixed practice')
        return slug


class DrillTopicSummary(BaseModel):
    slug: str
    lesson: int | None
    title: str
    summary: str
    total: int  # exercises in the topic
    seen: int  # answered at least once
    right: int  # answered correctly the last time
    due: int  # seen before and due to be tested again
    solid: bool  # at least 80% of all exercises right the last time
    unlocked: bool  # its lesson is learned, so mixed practice includes it


class DrillTopicOut(DrillTopicSummary):
    blocks: list[dict]
    chapter: ChapterRef | None


class DrillTopicSaved(BaseModel):
    slug: str
    created: bool
    drills: int
    kept: int  # unchanged exercises, which keep their progress


class UnitIn(BaseModel):
    position: int = Field(ge=1, le=200)  # the lesson number
    # Only needed for a lesson that is not in the course plan; a planned lesson keeps its title.
    title: str | None = Field(default=None, min_length=1, max_length=200)
    chapter: str | None = Field(default=None, max_length=80)  # slug of the unit's grammar chapter
    words: list[WordIn] = Field(min_length=1, max_length=60)


LessonStatus = Literal["planned", "ready", "learned", "review"]


class UnitSummary(BaseModel):
    id: int
    position: int
    title: str
    # Staged words for a lesson not yet learned; words in the review pool once learned.
    words: int
    chapter: str | None
    practice: str | None  # the lesson's grammar exercises, if any
    learned: bool
    learned_via: str | None
    # Learned lessons only: words added to the lesson since, not learned yet.
    new_words: int
    # planned: not written yet; ready: has words or exercises, can be learned; learned;
    # review: a checkpoint or assessment, practised over its lesson range.
    status: LessonStatus
    level: str | None
    unit_number: int | None
    unit_title: str | None
    grammar: str | None
    goals: str | None
    kind: str
    review_from: int | None
    review_to: int | None


class UnitOut(UnitSummary):
    topic: str
    preview: list[WordIn]


class UnitLearned(BaseModel):
    topic: str
    words_added: int
    words_already_known: int


# --- Conversation practice ---------------------------------------------------------

Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", min_length=3, max_length=80)]
ShortText = Annotated[str, Field(min_length=1, max_length=300)]


class Phrase(BaseModel):
    de: ShortText
    en: ShortText


class MissionIn(BaseModel):
    """A role-play for one lesson. English, except `opener` and the phrases."""

    slug: Slug
    lesson: int = Field(ge=1, le=200)
    title: str = Field(min_length=1, max_length=200)
    situation: str = Field(min_length=1, max_length=600)  # told to the learner as "you"
    partner: ShortText  # who Claude plays
    opener: ShortText  # the partner's first line, in German
    goals: list[ShortText] = Field(min_length=2, max_length=6)  # what the learner has to get done
    phrases: list[Phrase] = Field(min_length=3, max_length=10)  # only grammar taught by `lesson`


class MissionSummary(BaseModel):
    slug: str
    lesson: int
    title: str
    unlocked: bool  # its lesson (or a checkpoint's whole range) is learned
    times_done: int
    goals_reached: int | None  # last time; null if never judged by Claude
    goals_total: int


class MissionOut(MissionSummary):
    situation: str
    partner: str
    opener: str
    goals: list[str]
    phrases: list[Phrase]
    feedback: str | None
    prompt: str  # what to paste into Claude to start the role-play


class MissionFinished(BaseModel):
    slug: str
    times_done: int
    saved: ImportResult


class Speaker(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    voice: Literal["female", "male"]


class DialogueLine(BaseModel):
    speaker: Literal[0, 1]  # index into `speakers`
    de: ShortText
    en: ShortText


class DialogueQuestion(BaseModel):
    question: ShortText
    options: list[ShortText] = Field(min_length=2, max_length=4)
    answer: ShortText  # one of the options
    explanation: ShortText  # the line that gives it away

    @model_validator(mode="after")
    def answer_is_an_option(self):
        if len(set(self.options)) != len(self.options):
            raise ValueError("the options must differ")
        if self.answer not in self.options:
            raise ValueError(f"the answer {self.answer!r} must be one of the options")
        return self


class DialogueIn(BaseModel):
    slug: Slug
    lesson: int = Field(ge=1, le=200)
    title: str = Field(min_length=1, max_length=200)
    setting: ShortText  # one English sentence that gives nothing away
    speakers: list[Speaker] = Field(min_length=2, max_length=2)
    lines: list[DialogueLine] = Field(min_length=4, max_length=30)
    questions: list[DialogueQuestion] = Field(min_length=2, max_length=8)


class DialogueSummary(BaseModel):
    slug: str
    lesson: int
    title: str
    unlocked: bool
    times_done: int
    last_correct: int | None
    questions_total: int


class DialogueOut(DialogueSummary):
    setting: str
    speakers: list[Speaker]
    lines: list[DialogueLine]
    questions: list[DialogueQuestion]


class TalkSaved(BaseModel):
    slug: str
    created: bool


class DialogueResultIn(BaseModel):
    correct: int = Field(ge=0, le=8)


AloudKind = Literal["word", "drill"]
AloudRating = Literal["said", "almost", "missed"]


class AloudItem(BaseModel):
    kind: AloudKind
    id: int
    prompt: str  # English
    answer: str  # German
    seconds: int  # time to start and finish saying it


class AloudAnswerIn(BaseModel):
    kind: AloudKind
    id: int
    rating: AloudRating


class AloudAnswersIn(BaseModel):
    answers: list[AloudAnswerIn] = Field(min_length=1, max_length=50)
