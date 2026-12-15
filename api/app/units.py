"""Course units: new words staged by the Claude project, learned in the app.

Staged words live in ``unit_words`` and enter ``words`` only on learn, so
reviews, stats and reminders never see material the learner has not met."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.importer import apply_import
from app.models import Unit, UnitWord, Word
from app.schemas import (
    ImportIn,
    UnitIn,
    UnitLearned,
    UnitOut,
    UnitSummary,
    WordIn,
)


class UnitLearnedError(Exception):
    """The unit was already learned, so its words can no longer be replaced."""


def topic_for(unit: Unit) -> str:
    # Same "Lesson N: title" shape as the existing words, so the vocab book groups them.
    return f"Lesson {unit.position}: {unit.title}"[:100]


def save_unit(db: Session, data: UnitIn) -> UnitSummary:
    unit = db.scalar(select(Unit).where(Unit.position == data.position))
    if unit is None:
        unit = Unit(position=data.position, title=data.title)
        db.add(unit)
        db.flush()
    elif unit.learned_at is not None:
        raise UnitLearnedError(f"Unit {data.position} is already learned; its words can't change.")
    unit.title = data.title
    unit.chapter_slug = data.chapter
    for old in db.scalars(select(UnitWord).where(UnitWord.unit_id == unit.id)):
        db.delete(old)
    db.flush()
    for w in data.words:
        db.add(UnitWord(unit_id=unit.id, payload=w.model_dump(mode="json", exclude_none=True)))
    db.commit()
    return _summary(db, unit)


def _summary(db: Session, unit: Unit) -> UnitSummary:
    count = db.scalar(select(func.count()).where(UnitWord.unit_id == unit.id)) or 0
    return UnitSummary(
        id=unit.id,
        position=unit.position,
        title=unit.title,
        words=count,
        chapter=unit.chapter_slug,
        learned=unit.learned_at is not None,
        learned_via=unit.learned_via,
    )


def list_units(db: Session) -> list[UnitSummary]:
    return [_summary(db, u) for u in db.scalars(select(Unit).order_by(Unit.position))]


def get_unit(db: Session, unit_id: int) -> UnitOut | None:
    unit = db.get(Unit, unit_id)
    if unit is None:
        return None
    rows = db.scalars(select(UnitWord).where(UnitWord.unit_id == unit.id).order_by(UnitWord.id))
    return UnitOut(
        **_summary(db, unit).model_dump(),
        topic=topic_for(unit),
        preview=[WordIn.model_validate(r.payload) for r in rows],
    )


def learn_unit(db: Session, unit_id: int) -> UnitLearned | None:
    """Move the unit's words into the review pool, due now. Safe to repeat: a
    word the learner already has keeps its schedule."""
    unit = db.get(Unit, unit_id)
    if unit is None:
        return None
    topic = topic_for(unit)
    rows = list(db.scalars(select(UnitWord).where(UnitWord.unit_id == unit.id)))
    words = []
    for r in rows:
        w = WordIn.model_validate(r.payload)
        known = db.scalar(
            select(Word.id).where(
                Word.lemma == w.lemma,
                Word.article.is_(None) if w.article is None else Word.article == w.article,
            )
        )
        # A word already learned elsewhere keeps its own lesson grouping.
        words.append(w if known else w.model_copy(update={"topic": topic}))
    result = apply_import(db, ImportIn(words=words))
    if unit.learned_at is None:
        unit.learned_at = datetime.now(UTC)
        unit.learned_via = "app"
        db.commit()
    return UnitLearned(
        topic=topic, words_added=result.words_created, words_already_known=result.words_updated
    )


def learned_in_app(db: Session, limit: int = 10) -> list[Unit]:
    stmt = (
        select(Unit).where(Unit.learned_via == "app").order_by(Unit.learned_at.desc()).limit(limit)
    )
    return list(db.scalars(stmt))
