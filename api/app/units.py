"""The course: lessons (``units`` rows, position = lesson number) grouped by
level and unit, and the new words the Claude project stages for each lesson.

Staged words live in ``unit_words`` and enter ``words`` only on learn, so
reviews, stats and reminders never see material the learner has not met.

Words are tied to a lesson by number, through their topic ("Lesson 15: ..."),
never by title: the course plan's titles differ from the older topic strings."""

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.importer import apply_import
from app.models import GrammarChapter, Mistake, Unit, UnitWord, Word
from app.schemas import (
    ImportIn,
    UnitIn,
    UnitLearned,
    UnitOut,
    UnitSummary,
    WordIn,
)


class UnitError(Exception):
    """A request the lesson's state does not allow (HTTP 409)."""


class UnitLearnedError(UnitError):
    """The unit was already learned, so its words can no longer be replaced."""


def topic_for(unit: Unit) -> str:
    # Same "Lesson N: title" shape as the existing words, so the vocab book groups them.
    return f"Lesson {unit.position}: {unit.title}"[:100]


def topic_prefix(n: int) -> str:
    # The colon matters: "Lesson 1:%" must not match "Lesson 15: ...".
    return f"Lesson {n}:%"


def lesson_range(unit: Unit) -> list[int]:
    if unit.review_from is not None and unit.review_to is not None:
        return list(range(unit.review_from, unit.review_to + 1))
    return [unit.position]


def save_unit(db: Session, data: UnitIn) -> UnitSummary:
    unit = db.scalar(select(Unit).where(Unit.position == data.position))
    if unit is None:
        if not data.title:
            raise UnitError(
                f"Lesson {data.position} is not in the course plan, so give it a title."
            )
        unit = Unit(position=data.position, title=data.title)
        db.add(unit)
        db.flush()
    elif unit.learned_at is not None:
        raise UnitLearnedError(f"Unit {data.position} is already learned; its words can't change.")
    elif unit.kind != "lesson":
        raise UnitError(
            f"Lesson {data.position} is a {unit.kind}: it revises, it has no new words."
        )
    elif unit.level is None and data.title:
        unit.title = data.title  # the course plan's own titles are never overwritten
    unit.chapter_slug = data.chapter
    for old in db.scalars(select(UnitWord).where(UnitWord.unit_id == unit.id)):
        db.delete(old)
    db.flush()
    for w in data.words:
        db.add(UnitWord(unit_id=unit.id, payload=w.model_dump(mode="json", exclude_none=True)))
    db.commit()
    return _summaries(db, [unit])[0]


def _summaries(db: Session, units: list[Unit]) -> list[UnitSummary]:
    if not units:
        return []
    staged = dict(
        db.execute(
            select(UnitWord.unit_id, func.count())
            .where(UnitWord.unit_id.in_([u.id for u in units]))
            .group_by(UnitWord.unit_id)
        ).all()
    )
    # Known words per lesson number, from their "Lesson N: ..." topic.
    known: dict[int, int] = {}
    for topic, count in db.execute(
        select(Word.topic, func.count()).where(Word.topic.like("Lesson %:%")).group_by(Word.topic)
    ):
        head = topic.split(":", 1)[0].removeprefix("Lesson ").strip()
        if head.isdigit():
            known[int(head)] = known.get(int(head), 0) + count
    chapters: dict[int, str] = {}
    for lesson, slug in db.execute(
        select(GrammarChapter.lesson, GrammarChapter.slug)
        .where(GrammarChapter.lesson.is_not(None))
        .order_by(GrammarChapter.id)
    ):
        chapters.setdefault(lesson, slug)

    out = []
    for u in units:
        learned = u.learned_at is not None
        if u.kind != "lesson":
            status = "learned" if learned else "review"
        elif learned:
            status = "learned"
        else:
            status = "ready" if staged.get(u.id) else "planned"
        out.append(
            UnitSummary(
                id=u.id,
                position=u.position,
                title=u.title,
                words=known.get(u.position, 0) if learned else staged.get(u.id, 0),
                chapter=u.chapter_slug or chapters.get(u.position),
                learned=learned,
                learned_via=u.learned_via,
                status=status,
                level=u.level,
                unit_number=u.unit_number,
                unit_title=u.unit_title,
                grammar=u.grammar,
                goals=u.goals,
                kind=u.kind,
                review_from=u.review_from,
                review_to=u.review_to,
            )
        )
    return out


def list_units(db: Session) -> list[UnitSummary]:
    return _summaries(db, list(db.scalars(select(Unit).order_by(Unit.position))))


def get_unit(db: Session, unit_id: int) -> UnitOut | None:
    unit = db.get(Unit, unit_id)
    if unit is None:
        return None
    rows = db.scalars(select(UnitWord).where(UnitWord.unit_id == unit.id).order_by(UnitWord.id))
    return UnitOut(
        **_summaries(db, [unit])[0].model_dump(),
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
    if not rows and unit.learned_at is None:
        raise UnitError(f"Lesson {unit.position} isn't written yet: it has no words to learn.")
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


def lesson_items(db: Session, position: int, limit: int) -> tuple[list[Word], list[Mistake]]:
    """Revise one lesson (or a checkpoint's range): its words, shakiest first,
    plus mistakes linked to grammar chapters of those lessons."""
    unit = db.scalar(select(Unit).where(Unit.position == position))
    lessons = lesson_range(unit) if unit else [position]
    order = (Word.ease.asc(), Word.repetitions.asc(), Word.due_at.asc())
    words = list(
        db.scalars(
            select(Word)
            .where(or_(*(Word.topic.like(topic_prefix(n)) for n in lessons)))
            .order_by(*order)
            .limit(limit)
        )
    )
    mistakes = list(
        db.scalars(
            select(Mistake)
            .join(GrammarChapter, Mistake.chapter_id == GrammarChapter.id)
            .where(GrammarChapter.lesson.in_(lessons))
            .order_by(Mistake.ease.asc(), Mistake.due_at.asc())
            .limit(max(1, limit // 4))
        )
    )
    return words, mistakes


def next_to_prepare(db: Session) -> Unit | None:
    """The first planned lesson with no staged words: what the Claude project should write next."""
    has_words = select(UnitWord.id).where(UnitWord.unit_id == Unit.id).exists()
    return db.scalar(
        select(Unit)
        .where(Unit.learned_at.is_(None), Unit.kind == "lesson", ~has_words)
        .order_by(Unit.position)
        .limit(1)
    )


def learned_in_app(db: Session, limit: int = 10) -> list[Unit]:
    stmt = (
        select(Unit).where(Unit.learned_via == "app").order_by(Unit.learned_at.desc()).limit(limit)
    )
    return list(db.scalars(stmt))
