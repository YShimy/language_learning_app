"""Grammar practice: topics with a fixed set of exercises, kept apart from the
daily word reviews.

Each drill has an SM-2 schedule like a word, used only to choose what to ask
next: first what is due again, then what was never asked, then the shakiest.
Drills never count as due reviews; answers do count towards the daily goal."""

import random
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import exercises
from app.models import Drill, DrillTopic, GrammarChapter, Unit
from app.schemas import (
    ChapterRef,
    DrillTopicIn,
    DrillTopicOut,
    DrillTopicSaved,
    DrillTopicSummary,
    Exercise,
)

MIXED = "mixed"  # the pseudo-topic that practises every learned topic
SOLID_SHARE = 0.8


def is_seen(d: Drill) -> bool:
    return d.interval_days > 0  # any answer, right or wrong, sets an interval


def is_right(d: Drill) -> bool:
    return d.repetitions > 0  # a wrong answer resets repetitions to 0


def save_topic(db: Session, data: DrillTopicIn) -> DrillTopicSaved:
    """Create the topic, or replace it if the slug exists. A drill with the same
    type, prompt and answer keeps its progress; drills left out are deleted."""
    topic = db.scalar(select(DrillTopic).where(DrillTopic.slug == data.slug))
    created = topic is None
    if topic is None:
        topic = DrillTopic(slug=data.slug)
        db.add(topic)
    topic.lesson = data.lesson
    topic.chapter_slug = data.chapter
    topic.title = data.title
    topic.summary = data.summary
    topic.blocks = [b.model_dump(exclude_none=True) for b in data.blocks]
    db.flush()

    def key(content: dict) -> tuple[str, str, str]:
        return content["type"], content["prompt"], content["answer"]

    existing = {
        key(d.content): d for d in db.scalars(select(Drill).where(Drill.topic_id == topic.id))
    }
    kept = 0
    for position, item in enumerate(data.drills, start=1):
        content = item.model_dump(exclude_defaults=True)
        drill = existing.pop(key(content), None)
        if drill is None:
            db.add(Drill(topic_id=topic.id, position=position, content=content))
        else:
            drill.position, drill.content = position, content
            kept += 1
    for gone in existing.values():
        db.delete(gone)
    db.commit()
    return DrillTopicSaved(slug=topic.slug, created=created, drills=len(data.drills), kept=kept)


def _load(db: Session) -> list[tuple[DrillTopic, list[Drill]]]:
    """Every topic in course order, with its drills. A few hundred short rows."""
    topics = list(
        db.scalars(select(DrillTopic).order_by(DrillTopic.lesson.asc().nulls_last(), DrillTopic.id))
    )
    by_topic: dict[int, list[Drill]] = {t.id: [] for t in topics}
    for d in db.scalars(select(Drill).order_by(Drill.position, Drill.id)):
        by_topic[d.topic_id].append(d)
    return [(t, by_topic[t.id]) for t in topics]


def _learned_lessons(db: Session) -> set[int]:
    return set(db.scalars(select(Unit.position).where(Unit.learned_at.is_not(None))))


def _summary(
    topic: DrillTopic, drills: Sequence[Drill], learned: set[int], now: datetime
) -> DrillTopicSummary:
    right = sum(is_right(d) for d in drills)
    return DrillTopicSummary(
        slug=topic.slug,
        lesson=topic.lesson,
        title=topic.title,
        summary=topic.summary,
        total=len(drills),
        seen=sum(is_seen(d) for d in drills),
        right=right,
        due=sum(is_seen(d) and d.due_at <= now for d in drills),
        solid=bool(drills) and right >= SOLID_SHARE * len(drills),
        unlocked=topic.lesson is None or topic.lesson in learned,
    )


def list_topics(db: Session, now: datetime) -> list[DrillTopicSummary]:
    learned = _learned_lessons(db)
    return [_summary(t, ds, learned, now) for t, ds in _load(db)]


def weak_topics(db: Session, now: datetime, limit: int = 5) -> list[dict]:
    """Topics practised but not solid yet, weakest first, for Claude's study plan."""
    weak = [t for t in list_topics(db, now) if t.seen and not t.solid]
    weak.sort(key=lambda t: t.right / t.seen)
    return [
        {"title": t.title, "answered": t.seen, "right_last_time": t.right, "exercises": t.total}
        for t in weak[:limit]
    ]


def _chapter_refs(db: Session, topics: Sequence[DrillTopic]) -> dict[int, ChapterRef]:
    """topic id -> the chapter to read: the one it names, else its lesson's."""
    by_slug: dict[str, ChapterRef] = {}
    by_lesson: dict[int, ChapterRef] = {}
    for slug, title, lesson in db.execute(
        select(GrammarChapter.slug, GrammarChapter.title, GrammarChapter.lesson).order_by(
            GrammarChapter.id
        )
    ):
        by_slug[slug] = ref = ChapterRef(slug=slug, title=title)
        if lesson is not None:
            by_lesson.setdefault(lesson, ref)
    refs = {t.id: by_slug.get(t.chapter_slug or "") or by_lesson.get(t.lesson or 0) for t in topics}
    return {topic_id: ref for topic_id, ref in refs.items() if ref}


def get_topic(db: Session, slug: str, now: datetime) -> DrillTopicOut | None:
    topic = db.scalar(select(DrillTopic).where(DrillTopic.slug == slug))
    if topic is None:
        return None
    drills = list(db.scalars(select(Drill).where(Drill.topic_id == topic.id)))
    return DrillTopicOut(
        **_summary(topic, drills, _learned_lessons(db), now).model_dump(),
        blocks=topic.blocks,
        chapter=_chapter_refs(db, [topic]).get(topic.id),
    )


def pick_topic_drills(drills: Sequence[Drill], limit: int, now: datetime) -> list[Drill]:
    """One topic's round: due again, then unasked (easy to hard), then shakiest."""

    def order(d: Drill):
        if not is_seen(d):
            return (1, d.position, 0)
        if d.due_at <= now:
            return (0, d.due_at.timestamp(), d.position)
        return (2, d.ease, d.due_at.timestamp())

    return sorted(drills, key=order)[:limit]


def pick_mixed_drills(
    topics: Sequence[Sequence[Drill]], limit: int, now: datetime, rng: random.Random
) -> list[Drill]:
    """A round across topics, weakest topics first and one drill from each before
    any gets a second. Unasked drills come in random order, so a first mixed
    round is a fair check of the whole level and not only its easiest questions."""

    def rank(d: Drill):
        stage = 1 if not is_seen(d) else 0 if d.due_at <= now else 2
        return (stage, rng.random())

    queues = [sorted(ds, key=rank) for ds in topics if ds]
    queues.sort(key=lambda ds: (sum(map(is_right, ds)) / len(ds), rng.random()))
    picked: list[Drill] = []
    for turn in range(max(map(len, queues), default=0)):
        picked += [q[turn] for q in queues if turn < len(q)]
        if len(picked) >= limit:
            break
    picked = picked[:limit]
    rng.shuffle(picked)
    return picked


def practice(
    db: Session, slug: str, limit: int, now: datetime, rng: random.Random
) -> list[Exercise] | None:
    """Exercises for one topic, or for every learned topic when slug is "mixed".
    None if there is no such topic."""
    loaded = _load(db)
    if slug == MIXED:
        learned = _learned_lessons(db)
        loaded = [(t, ds) for t, ds in loaded if t.lesson is None or t.lesson in learned]
        picked = pick_mixed_drills([ds for _, ds in loaded], limit, now, rng)
    else:
        loaded = [(t, ds) for t, ds in loaded if t.slug == slug]
        if not loaded:
            return None
        picked = pick_topic_drills(loaded[0][1], limit, now)
    refs = _chapter_refs(db, [t for t, _ in loaded])
    return [exercises.drill_exercise(d, rng, refs.get(d.topic_id)) for d in picked]
