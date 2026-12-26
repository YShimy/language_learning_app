"""Grammar chapters: save (upsert by slug), list, read, and the mistakes linked to them."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import GrammarChapter, Mistake
from app.schemas import (
    ChapterIn,
    ChapterOut,
    ChapterSaved,
    ChapterSummary,
    MistakeOut,
)


def save_chapter(db: Session, user_id: int, data: ChapterIn) -> ChapterSaved:
    """Create the chapter, or replace its content if the slug exists. Mistakes
    already linked to it stay linked; the count returned is this user's."""
    chapter = db.scalar(select(GrammarChapter).where(GrammarChapter.slug == data.slug))
    created = chapter is None
    if chapter is None:
        chapter = GrammarChapter(slug=data.slug)
        db.add(chapter)
    chapter.lesson = data.lesson
    chapter.title = data.title
    chapter.summary = data.summary
    chapter.when_to_use = data.when_to_use
    chapter.blocks = [b.model_dump(exclude_none=True) for b in data.blocks]
    db.flush()
    mine = (Mistake.user_id == user_id, Mistake.chapter_id == chapter.id)
    linked = db.scalar(select(func.count()).where(*mine)) or 0
    db.commit()
    return ChapterSaved(
        slug=chapter.slug, created=created, blocks=len(chapter.blocks), linked_mistakes=linked
    )


def list_chapters(db: Session, user_id: int) -> list[ChapterSummary]:
    counts = dict(
        db.execute(
            select(Mistake.chapter_id, func.count())
            .where(Mistake.user_id == user_id, Mistake.chapter_id.is_not(None))
            .group_by(Mistake.chapter_id)
        ).all()
    )
    chapters = db.scalars(
        select(GrammarChapter).order_by(GrammarChapter.lesson.asc().nulls_last(), GrammarChapter.id)
    )
    return [
        ChapterSummary(
            slug=c.slug,
            lesson=c.lesson,
            title=c.title,
            summary=c.summary,
            examples=sum(1 for b in c.blocks if b.get("type") == "example"),
            mistakes=counts.get(c.id, 0),
        )
        for c in chapters
    ]


def get_chapter(db: Session, user_id: int, slug: str) -> ChapterOut | None:
    chapter = db.scalar(select(GrammarChapter).where(GrammarChapter.slug == slug))
    if chapter is None:
        return None
    mistakes = db.scalars(
        select(Mistake)
        .where(Mistake.user_id == user_id, Mistake.chapter_id == chapter.id)
        .order_by(Mistake.times_seen.desc(), Mistake.id.desc())
    )
    return ChapterOut(
        slug=chapter.slug,
        lesson=chapter.lesson,
        title=chapter.title,
        summary=chapter.summary,
        when_to_use=chapter.when_to_use,
        blocks=chapter.blocks,
        mistakes=[MistakeOut.model_validate(m) for m in mistakes],
    )


def chapter_mistakes(db: Session, user_id: int, slug: str, limit: int) -> list[Mistake]:
    """The mistakes linked to a chapter, most frequent first, for practising it."""
    stmt = (
        select(Mistake)
        .join(GrammarChapter, Mistake.chapter_id == GrammarChapter.id)
        .where(Mistake.user_id == user_id, GrammarChapter.slug == slug)
        .order_by(Mistake.times_seen.desc(), Mistake.id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt))


def chapter_refs(db: Session, mistakes: list[Mistake]) -> dict[int, tuple[str, str]]:
    """chapter id -> (slug, title), for the mistakes that have one."""
    ids = {m.chapter_id for m in mistakes if m.chapter_id}
    if not ids:
        return {}
    rows = db.execute(
        select(GrammarChapter.id, GrammarChapter.slug, GrammarChapter.title).where(
            GrammarChapter.id.in_(ids)
        )
    )
    return {r.id: (r.slug, r.title) for r in rows}
