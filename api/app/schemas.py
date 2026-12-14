from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ItemKind = Literal["word", "mistake"]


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
    topic: str | None = Field(default=None, max_length=100)

    _strip = field_validator("plural", "example", "topic", mode="before")(_blank_to_none)

    @field_validator("lemma", "translation")
    @classmethod
    def strip(cls, value: str) -> str:
        return value.strip()


class MistakeIn(BaseModel):
    wrong: str = Field(min_length=1)
    correct: str = Field(min_length=1)
    rule: str | None = None

    _strip = field_validator("rule", mode="before")(_blank_to_none)


class ImportIn(BaseModel):
    language_code: str = Field(default="de", pattern=r"^[a-z]{2,3}$")
    words: list[WordIn] = Field(default_factory=list, max_length=1000)
    mistakes: list[MistakeIn] = Field(default_factory=list, max_length=1000)


class SkippedLine(BaseModel):
    line: str
    reason: str


class ImportResult(BaseModel):
    words_created: int = 0
    words_updated: int = 0
    mistakes_created: int = 0
    mistakes_seen_again: int = 0
    skipped: list[SkippedLine] = Field(default_factory=list)


class WordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    article: str | None
    lemma: str
    plural: str | None
    translation: str
    example: str | None
    topic: str | None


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
