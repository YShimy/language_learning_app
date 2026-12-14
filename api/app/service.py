"""Queries shared by the REST API (the web app) and the MCP connector (Claude)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from app.models import Mistake, ReviewLog, Word
from app.schemas import ReviewCard, Stats


def now() -> datetime:
    return datetime.now(UTC)


def word_card(w: Word) -> ReviewCard:
    # English on the front: producing the German (with its article) is the
    # skill being trained, not recognising it.
    german = f"{w.article} {w.lemma}" if w.article else w.lemma
    if w.plural:
        german += f", die {w.plural}"
    return ReviewCard(kind="word", id=w.id, front=w.translation, back=german, note=w.example)


def mistake_card(m: Mistake) -> ReviewCard:
    return ReviewCard(kind="mistake", id=m.id, front=m.wrong, back=m.correct, note=m.rule)


def due_cards(db: Session, limit: int) -> list[ReviewCard]:
    t = now()
    words = db.scalars(select(Word).where(Word.due_at <= t).order_by(Word.due_at).limit(limit))
    mistakes = db.scalars(
        select(Mistake).where(Mistake.due_at <= t).order_by(Mistake.due_at).limit(limit)
    )
    items = sorted([*words, *mistakes], key=lambda i: i.due_at)[:limit]
    return [word_card(i) if isinstance(i, Word) else mistake_card(i) for i in items]


def stats(db: Session) -> Stats:
    t = now()
    due = sum(
        db.scalar(select(func.count()).select_from(m).where(m.due_at <= t)) or 0
        for m in (Word, Mistake)
    )
    return Stats(
        due_now=due,
        words=db.scalar(select(func.count()).select_from(Word)) or 0,
        mistakes=db.scalar(select(func.count()).select_from(Mistake)) or 0,
    )


def weak_mistakes(db: Session, limit: int = 5) -> list[Mistake]:
    """Mistakes made most often, then the ones failed most recently in review."""
    stmt = (
        select(Mistake)
        .order_by(Mistake.times_seen.desc(), Mistake.ease.asc(), Mistake.id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt))


def search_words(db: Session, q: str | None, limit: int) -> list[Word]:
    stmt = select(Word).order_by(func.lower(Word.lemma)).limit(limit)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(Word.lemma.ilike(pattern) | Word.translation.ilike(pattern))
    return list(db.scalars(stmt))


def progress(db: Session, days: int) -> list[dict]:
    """Reviews per UTC day for the last ``days`` days, with the share passed."""
    since = now() - timedelta(days=days)
    day = func.date(ReviewLog.reviewed_at)
    rows = db.execute(
        select(
            day.label("day"),
            func.count().label("reviews"),
            func.sum(cast(ReviewLog.grade >= 3, Integer)).label("passed"),
        )
        .where(ReviewLog.reviewed_at >= since)
        .group_by(day)
        .order_by(day)
    )
    return [
        {"day": r.day.isoformat(), "reviews": r.reviews, "passed": int(r.passed or 0)} for r in rows
    ]
