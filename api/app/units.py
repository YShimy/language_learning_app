"""The course: lessons (``units`` rows, position = lesson number) grouped by
level and unit, and the new words the Claude project stages for each lesson.

Lessons and their staged words (``unit_words``) are shared by every user. Learning
a lesson records it in ``unit_progress`` and copies its words into the user's own
``words``, so reviews, stats and reminders never see material they have not met.

Words are tied to a lesson by number, through their topic ("Lesson 15: ..."),
never by title: the course plan's titles differ from the older topic strings."""

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.importer import apply_import
from app.models import DrillTopic, GrammarChapter, Mistake, Unit, UnitProgress, UnitWord, Word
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


def _word_key(payload: dict) -> tuple[str | None, str]:
    return payload.get("article"), payload["lemma"]


def save_unit(db: Session, user_id: int, data: UnitIn) -> UnitSummary:
    """Write a lesson's words. Until somebody has learned the lesson, saving again
    replaces them. After that it only adds and corrects: a word people have
    learned must not disappear from its lesson."""
    unit = db.scalar(select(Unit).where(Unit.position == data.position))
    if unit is None:
        if not data.title:
            raise UnitError(
                f"Lesson {data.position} is not in the course plan, so give it a title."
            )
        unit = Unit(position=data.position, title=data.title)
        db.add(unit)
        db.flush()
    elif unit.kind != "lesson":
        raise UnitError(
            f"Lesson {data.position} is a {unit.kind}: it revises, it has no new words."
        )
    elif unit.level is None and data.title:
        unit.title = data.title  # the course plan's own titles are never overwritten
    unit.chapter_slug = data.chapter or unit.chapter_slug
    in_use = db.scalar(select(UnitProgress.unit_id).where(UnitProgress.unit_id == unit.id).limit(1))
    new = {
        _word_key(p): p for p in (w.model_dump(mode="json", exclude_none=True) for w in data.words)
    }
    for old in db.scalars(select(UnitWord).where(UnitWord.unit_id == unit.id)):
        if in_use is None:
            db.delete(old)
        elif _word_key(old.payload) in new:
            old.payload = old.payload | new.pop(_word_key(old.payload))
    db.flush()
    db.add_all(UnitWord(unit_id=unit.id, payload=p) for p in new.values())
    db.commit()
    return _summaries(db, user_id, [unit])[0]


def _summaries(db: Session, user_id: int, units: list[Unit]) -> list[UnitSummary]:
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
        select(Word.topic, func.count())
        .where(Word.user_id == user_id, Word.topic.like("Lesson %:%"))
        .group_by(Word.topic)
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

    practice: dict[int, str] = {}
    for lesson, slug in db.execute(
        select(DrillTopic.lesson, DrillTopic.slug)
        .where(DrillTopic.lesson.is_not(None))
        .order_by(DrillTopic.id)
    ):
        practice.setdefault(lesson, slug)
    # Lesson words the user doesn't have, for lessons that grew after they learned them.
    missing = dict(
        db.execute(
            select(UnitWord.unit_id, func.count())
            .where(
                UnitWord.unit_id.in_([u.id for u in units]),
                ~select(Word.id)
                .where(Word.user_id == user_id, Word.lemma == UnitWord.payload["lemma"].astext)
                .exists(),
            )
            .group_by(UnitWord.unit_id)
        ).all()
    )

    progress = {
        p.unit_id: p
        for p in db.scalars(select(UnitProgress).where(UnitProgress.user_id == user_id))
    }

    out = []
    for u in units:
        done = progress.get(u.id)
        learned = done is not None
        if u.kind != "lesson":
            status = "learned" if learned else "review"
        elif learned:
            status = "learned"
        else:
            status = "ready" if staged.get(u.id) or u.position in practice else "planned"
        out.append(
            UnitSummary(
                id=u.id,
                position=u.position,
                title=u.title,
                words=known.get(u.position, 0) if learned else staged.get(u.id, 0),
                chapter=u.chapter_slug or chapters.get(u.position),
                practice=practice.get(u.position),
                learned=learned,
                new_words=missing.get(u.id, 0) if learned else 0,
                learned_via=done.learned_via if done else None,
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


def list_units(db: Session, user_id: int) -> list[UnitSummary]:
    return _summaries(db, user_id, list(db.scalars(select(Unit).order_by(Unit.position))))


def get_unit(db: Session, user_id: int, unit_id: int) -> UnitOut | None:
    unit = db.get(Unit, unit_id)
    if unit is None:
        return None
    rows = db.scalars(select(UnitWord).where(UnitWord.unit_id == unit.id).order_by(UnitWord.id))
    return UnitOut(
        **_summaries(db, user_id, [unit])[0].model_dump(),
        topic=topic_for(unit),
        preview=[WordIn.model_validate(r.payload) for r in rows],
    )


def learn_unit(db: Session, user_id: int, unit_id: int) -> UnitLearned | None:
    """Copy the unit's words into the user's review pool, due now. Safe to repeat: a
    word the learner already has keeps its schedule."""
    unit = db.get(Unit, unit_id)
    if unit is None:
        return None
    topic = topic_for(unit)
    rows = list(db.scalars(select(UnitWord).where(UnitWord.unit_id == unit.id)))
    learned = db.get(UnitProgress, {"user_id": user_id, "unit_id": unit.id}) is not None
    has_drills = select(DrillTopic.id).where(DrillTopic.lesson == unit.position).limit(1)
    if not rows and not learned and db.scalar(has_drills) is None:
        # A pure grammar lesson has exercises and no words; this one has neither.
        raise UnitError(f"Lesson {unit.position} isn't written yet: it has nothing to learn.")
    words = []
    for r in rows:
        w = WordIn.model_validate(r.payload)
        known = db.scalar(
            select(Word.id).where(
                Word.user_id == user_id,
                Word.lemma == w.lemma,
                Word.article.is_(None) if w.article is None else Word.article == w.article,
            )
        )
        # A word already learned elsewhere keeps its own lesson grouping.
        words.append(w if known else w.model_copy(update={"topic": topic}))
    # apply_import commits, so the lesson and its words are saved together.
    db.execute(
        insert(UnitProgress)
        .values(user_id=user_id, unit_id=unit.id, learned_at=datetime.now(UTC), learned_via="app")
        .on_conflict_do_nothing()
    )
    result = apply_import(db, user_id, ImportIn(words=words))
    return UnitLearned(
        topic=topic, words_added=result.words_created, words_already_known=result.words_updated
    )


def lessons_covered(db: Session, position: int) -> list[int]:
    unit = db.scalar(select(Unit).where(Unit.position == position))
    return lesson_range(unit) if unit else [position]


def lesson_items(
    db: Session, user_id: int, position: int, limit: int
) -> tuple[list[Word], list[Mistake]]:
    """Revise one lesson (or a checkpoint's range): its words, shakiest first,
    plus mistakes linked to grammar chapters of those lessons."""
    lessons = lessons_covered(db, position)
    order = (Word.ease.asc(), Word.repetitions.asc(), Word.due_at.asc())
    words = list(
        db.scalars(
            select(Word)
            .where(
                Word.user_id == user_id, or_(*(Word.topic.like(topic_prefix(n)) for n in lessons))
            )
            .order_by(*order)
            .limit(limit)
        )
    )
    mistakes = list(
        db.scalars(
            select(Mistake)
            .join(GrammarChapter, Mistake.chapter_id == GrammarChapter.id)
            .where(Mistake.user_id == user_id, GrammarChapter.lesson.in_(lessons))
            .order_by(Mistake.ease.asc(), Mistake.due_at.asc())
            .limit(max(1, limit // 4))
        )
    )
    return words, mistakes


def next_to_prepare(db: Session, user_id: int) -> Unit | None:
    """The first planned lesson with no staged words: what the Claude project should write next."""
    has_words = select(UnitWord.id).where(UnitWord.unit_id == Unit.id).exists()
    learned = (
        select(UnitProgress.unit_id)
        .where(UnitProgress.unit_id == Unit.id, UnitProgress.user_id == user_id)
        .exists()
    )
    return db.scalar(
        select(Unit)
        .where(Unit.kind == "lesson", ~has_words, ~learned)
        .order_by(Unit.position)
        .limit(1)
    )


def learned_in_app(db: Session, user_id: int, limit: int = 10) -> list[tuple[Unit, UnitProgress]]:
    stmt = (
        select(Unit, UnitProgress)
        .join(UnitProgress, UnitProgress.unit_id == Unit.id)
        .where(UnitProgress.user_id == user_id, UnitProgress.learned_via == "app")
        .order_by(UnitProgress.learned_at.desc())
        .limit(limit)
    )
    return [(unit, done) for unit, done in db.execute(stmt)]


def learned_positions(db: Session, user_id: int) -> set[int]:
    """The numbers of the lessons this user has learned."""
    stmt = (
        select(Unit.position)
        .join(UnitProgress, UnitProgress.unit_id == Unit.id)
        .where(UnitProgress.user_id == user_id)
    )
    return set(db.scalars(stmt))
