from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import service, srs
from app.db import get_session
from app.importer import apply_import, parse_text
from app.models import Mistake, ReviewLog, Word
from app.schemas import (
    GradeIn,
    GradeOut,
    ImportIn,
    ImportResult,
    ItemKind,
    MistakeOut,
    ReviewCard,
    Stats,
    WordOut,
)

router = APIRouter(prefix="/api")
DbSession = Annotated[Session, Depends(get_session)]
MODELS: dict[str, type[Word] | type[Mistake]] = {"word": Word, "mistake": Mistake}


@router.get("/reviews/due", response_model=list[ReviewCard])
def due_reviews(db: DbSession, limit: int = Query(20, ge=1, le=100)):
    return service.due_cards(db, limit)


@router.post("/reviews/{kind}/{item_id}", response_model=GradeOut)
def grade_review(kind: ItemKind, item_id: int, body: GradeIn, db: DbSession):
    item = db.get(MODELS[kind], item_id, with_for_update=True)
    if item is None:
        raise HTTPException(404, f"{kind} {item_id} not found")

    before = srs.SrsState(item.ease, item.interval_days, item.repetitions)
    after = srs.review(before, body.grade)
    item.ease, item.interval_days, item.repetitions = (
        after.ease,
        after.interval_days,
        after.repetitions,
    )
    item.due_at = srs.next_due(service.now(), after)
    db.add(
        ReviewLog(
            item_kind=kind,
            item_id=item_id,
            grade=body.grade,
            interval_before=before.interval_days,
            interval_after=after.interval_days,
        )
    )
    db.commit()
    return GradeOut(
        kind=kind,
        id=item_id,
        interval_days=after.interval_days,
        ease=after.ease,
        due_at=item.due_at.isoformat(),
    )


@router.post("/import", response_model=ImportResult)
def import_json(data: ImportIn, db: DbSession):
    return apply_import(db, data)


@router.post("/import/text", response_model=ImportResult)
def import_text(
    db: DbSession,
    text: Annotated[str, Body(media_type="text/plain", max_length=200_000)],
    language_code: str = Query("de", pattern=r"^[a-z]{2,3}$"),
):
    words, mistakes, skipped = parse_text(text)
    result = apply_import(db, ImportIn(language_code=language_code, words=words, mistakes=mistakes))
    result.skipped = skipped
    return result


@router.get("/words", response_model=list[WordOut])
def list_words(db: DbSession, q: str | None = None, limit: int = Query(200, ge=1, le=1000)):
    return service.search_words(db, q, limit)


@router.get("/mistakes", response_model=list[MistakeOut])
def list_mistakes(db: DbSession, limit: int = Query(200, ge=1, le=1000)):
    stmt = select(Mistake).order_by(Mistake.times_seen.desc(), Mistake.id.desc()).limit(limit)
    return db.scalars(stmt).all()


@router.get("/stats", response_model=Stats)
def stats(db: DbSession):
    return service.stats(db)
