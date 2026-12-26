"""Queries shared by the REST API (the web app) and the MCP connector (Claude)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Integer, String, cast, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import srs
from app.models import Drill, DrillProgress, Mistake, ReviewLog, Word
from app.schemas import GradedKind, ReviewCard, Stats, VocabOut, WordOut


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


MODELS: dict[str, type[Word] | type[Mistake]] = {"word": Word, "mistake": Mistake}


def owned_item(
    db: Session, user_id: int, kind: GradedKind, item_id: int
) -> Word | Mistake | DrillProgress | None:
    """The user's own row that a grade for this item moves, locked, or None if it
    isn't theirs: ids come from the client, so another user's id must not work.
    A drill is shared, so its first answer starts the user's progress row."""
    if kind == "drill":
        if db.get(Drill, item_id) is None:
            return None
        db.execute(
            insert(DrillProgress).values(user_id=user_id, drill_id=item_id).on_conflict_do_nothing()
        )
        return db.get(
            DrillProgress, {"user_id": user_id, "drill_id": item_id}, with_for_update=True
        )
    model = MODELS[kind]
    return db.scalar(
        select(model).where(model.id == item_id, model.user_id == user_id).with_for_update()
    )


def apply_grade(
    db: Session,
    kind: GradedKind,
    item: Word | Mistake | DrillProgress,
    grade: int,
    exercise_type: str | None = None,
    outcome: str | None = None,
) -> None:
    """Move an item's SM-2 schedule by one answer and log it. The caller commits."""
    before = srs.SrsState(item.ease, item.interval_days, item.repetitions)
    after = srs.review(before, grade)
    item.ease, item.interval_days, item.repetitions = (
        after.ease,
        after.interval_days,
        after.repetitions,
    )
    item.due_at = srs.next_due(now(), after)
    db.add(
        ReviewLog(
            item_kind=kind,
            user_id=item.user_id,
            item_id=item.drill_id if isinstance(item, DrillProgress) else item.id,
            grade=grade,
            interval_before=before.interval_days,
            interval_after=after.interval_days,
            exercise_type=exercise_type,
            outcome=outcome,
        )
    )


def practice_items(
    db: Session, user_id: int, limit: int, topic: str | None = None
) -> tuple[list[Word], list[Mistake]]:
    """Extra practice when nothing is due: the shakiest items first (lowest
    ease, then fewest successful repetitions), soonest-due as the tiebreak."""
    order = (Word.ease.asc(), Word.repetitions.asc(), Word.due_at.asc())
    stmt = select(Word).where(Word.user_id == user_id).order_by(*order).limit(limit)
    if topic is not None:
        # Practising one lesson: its words only, no mistakes.
        return list(db.scalars(stmt.where(Word.topic == topic))), []
    words = list(db.scalars(stmt))
    morder = (Mistake.ease.asc(), Mistake.repetitions.asc(), Mistake.due_at.asc())
    mistakes = list(
        db.scalars(
            select(Mistake)
            .where(Mistake.user_id == user_id)
            .order_by(*morder)
            .limit(max(1, limit // 4))
        )
    )
    return words, mistakes


def due_items(db: Session, user_id: int, limit: int) -> list[Word | Mistake]:
    """The oldest due words and mistakes, mixed."""
    t = now()
    items: list[Word | Mistake] = []
    for model in (Word, Mistake):
        stmt = select(model).where(model.user_id == user_id, model.due_at <= t)
        items += db.scalars(stmt.order_by(model.due_at).limit(limit))
    return sorted(items, key=lambda i: i.due_at)[:limit]


def due_cards(db: Session, user_id: int, limit: int) -> list[ReviewCard]:
    items = due_items(db, user_id, limit)
    return [word_card(i) if isinstance(i, Word) else mistake_card(i) for i in items]


def stats(db: Session, user_id: int) -> Stats:
    t = now()

    def count(model: type[Word] | type[Mistake], *where) -> int:
        stmt = select(func.count()).select_from(model).where(model.user_id == user_id, *where)
        return db.scalar(stmt) or 0

    return Stats(
        due_now=sum(count(m, m.due_at <= t) for m in (Word, Mistake)),
        words=count(Word),
        mistakes=count(Mistake),
    )


def weak_mistakes(db: Session, user_id: int, limit: int = 5) -> list[Mistake]:
    """Mistakes made most often, then the ones failed most recently in review."""
    stmt = (
        select(Mistake)
        .where(Mistake.user_id == user_id)
        .order_by(Mistake.times_seen.desc(), Mistake.ease.asc(), Mistake.id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt))


def search_words(db: Session, user_id: int, q: str | None, limit: int) -> list[Word]:
    stmt = select(Word).where(Word.user_id == user_id).order_by(func.lower(Word.lemma)).limit(limit)
    if q:
        pattern = f"%{q}%"
        stmt = stmt.where(Word.lemma.ilike(pattern) | Word.translation.ilike(pattern))
    return list(db.scalars(stmt))


STRONG_INTERVAL_DAYS = 21
LAPSE_WINDOW_DAYS = 60
DIFFICULT_LAPSES = 2
DIFFICULT_EASE = 1.9


def vocab(db: Session, user_id: int, q: str | None, limit: int) -> list[VocabOut]:
    """Words for the vocab book, with strength (new / learning / strong) and a
    difficult flag (failed twice recently, or the scheduler has made it a hard card)."""
    words = search_words(db, user_id, q, limit)
    since = now() - timedelta(days=LAPSE_WINDOW_DAYS)
    rows = db.execute(
        select(
            ReviewLog.item_id,
            func.count().label("reviews"),
            func.count()
            .filter((ReviewLog.grade < 3) & (ReviewLog.reviewed_at >= since))
            .label("lapses"),
        )
        .where(ReviewLog.user_id == user_id, ReviewLog.item_kind == "word")
        .group_by(ReviewLog.item_id)
    )
    seen = {r.item_id: (r.reviews, r.lapses) for r in rows}
    out = []
    for w in words:
        reviews, lapses = seen.get(w.id, (0, 0))
        if w.interval_days >= STRONG_INTERVAL_DAYS:
            strength = "strong"
        elif reviews == 0 and w.interval_days == 0:
            strength = "new"
        else:
            strength = "learning"
        difficult = lapses >= DIFFICULT_LAPSES or (reviews > 0 and w.ease <= DIFFICULT_EASE)
        base = WordOut.model_validate(w).model_dump()
        out.append(
            VocabOut(
                **base, starred=w.starred, strength=strength, lapses=lapses, difficult=difficult
            )
        )
    return out


def progress_snapshot(db: Session, user_id: int) -> dict:
    """Goal, streak and week strip, plus what is due now."""
    from app import progress as goal

    data = goal.snapshot(db, user_id, now())
    data["due_now"] = stats(db, user_id).due_now
    return data


def progress(db: Session, user_id: int, days: int) -> list[dict]:
    """Reviews per UTC day for the last ``days`` days, with the share passed."""
    since = now() - timedelta(days=days)
    day = func.date(ReviewLog.reviewed_at)
    rows = db.execute(
        select(
            day.label("day"),
            func.count().label("reviews"),
            func.sum(cast(ReviewLog.grade >= 3, Integer)).label("passed"),
        )
        .where(ReviewLog.user_id == user_id, ReviewLog.reviewed_at >= since)
        .group_by(day)
        .order_by(day)
    )
    return [
        {"day": r.day.isoformat(), "reviews": r.reviews, "passed": int(r.passed or 0)} for r in rows
    ]


WIDGET_ROTATION = timedelta(hours=3)  # the widget reloads about this often


def widget_slot(at: datetime) -> int:
    """Which 3-hour window `at` falls in: the seed of the widget's shuffle."""
    return int(at.timestamp() // WIDGET_ROTATION.total_seconds())


def widget_cards(db: Session, user_id: int, limit: int, slot: int | None = None) -> dict:
    """Cards for the home-screen widget: due words first, then the rest,
    each group shuffled with a seed that changes every 3 hours. A fixed sort
    returned the same 30 cards whenever more than 30 words were due."""
    seed = widget_slot(now()) if slot is None else slot
    shuffle = func.md5(func.concat(cast(Word.id, String), "-", str(seed)))
    order = (
        (Word.due_at > now()).asc(),  # due now first
        shuffle,
    )
    words = db.scalars(select(Word).where(Word.user_id == user_id).order_by(*order).limit(limit))
    return {
        "cards": [
            {
                "article": w.article,
                "lemma": w.lemma,
                "plural": w.plural,
                "pos": w.pos,
                "translation": w.translation,
                "example": w.example,
                "example_translation": w.example_translation,
            }
            for w in words
        ]
    }
