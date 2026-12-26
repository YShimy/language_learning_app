"""Grammar practice: topics with a fixed set of exercises, kept apart from the
daily word reviews.

Topics and drills are shared; each user has their own SM-2 schedule per drill,
used only to choose what to ask next: first what is due again, then what was
never asked, then the shakiest. Drills never count as due reviews; answers do
count towards the daily goal."""

import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import exercises, units
from app.models import Drill, DrillProgress, DrillTopic, GrammarChapter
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


@dataclass(frozen=True)
class Asked:
    """A drill together with one user's progress on it (None = never answered)."""

    drill: Drill
    progress: DrillProgress | None

    @property
    def seen(self) -> bool:
        return self.progress is not None

    @property
    def right(self) -> bool:
        # A wrong answer resets repetitions to 0.
        return self.progress is not None and self.progress.repetitions > 0

    def due(self, now: datetime) -> bool:
        return self.progress is not None and self.progress.due_at <= now


def save_topic(db: Session, data: DrillTopicIn) -> DrillTopicSaved:
    """Create the topic, or replace it if the slug exists. A drill with the same
    type, prompt and answer keeps everyone's progress; drills left out are deleted."""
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


def _load(db: Session, user_id: int) -> list[tuple[DrillTopic, list[Asked]]]:
    """Every topic in course order, with its drills. A few hundred short rows."""
    topics = list(
        db.scalars(select(DrillTopic).order_by(DrillTopic.lesson.asc().nulls_last(), DrillTopic.id))
    )
    by_topic: dict[int, list[Asked]] = {t.id: [] for t in topics}
    rows = db.execute(
        select(Drill, DrillProgress)
        .outerjoin(
            DrillProgress,
            (DrillProgress.drill_id == Drill.id) & (DrillProgress.user_id == user_id),
        )
        .order_by(Drill.position, Drill.id)
    )
    for drill, progress in rows:
        by_topic[drill.topic_id].append(Asked(drill, progress))
    return [(t, by_topic[t.id]) for t in topics]


def _summary(
    topic: DrillTopic, drills: Sequence[Asked], learned: set[int], now: datetime
) -> DrillTopicSummary:
    right = sum(d.right for d in drills)
    return DrillTopicSummary(
        slug=topic.slug,
        lesson=topic.lesson,
        title=topic.title,
        summary=topic.summary,
        total=len(drills),
        seen=sum(d.seen for d in drills),
        right=right,
        due=sum(d.due(now) for d in drills),
        solid=bool(drills) and right >= SOLID_SHARE * len(drills),
        unlocked=topic.lesson is None or topic.lesson in learned,
    )


def list_topics(db: Session, user_id: int, now: datetime) -> list[DrillTopicSummary]:
    learned = units.learned_positions(db, user_id)
    return [_summary(t, ds, learned, now) for t, ds in _load(db, user_id)]


def weak_topics(db: Session, user_id: int, now: datetime, limit: int = 5) -> list[dict]:
    """Topics practised but not solid yet, weakest first, for Claude's study plan."""
    weak = [t for t in list_topics(db, user_id, now) if t.seen and not t.solid]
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


def get_topic(db: Session, user_id: int, slug: str, now: datetime) -> DrillTopicOut | None:
    found = next(((t, ds) for t, ds in _load(db, user_id) if t.slug == slug), None)
    if found is None:
        return None
    topic, asked = found
    return DrillTopicOut(
        **_summary(topic, asked, units.learned_positions(db, user_id), now).model_dump(),
        blocks=topic.blocks,
        chapter=_chapter_refs(db, [topic]).get(topic.id),
    )


def pick_topic_drills(drills: Sequence[Asked], limit: int, now: datetime) -> list[Asked]:
    """One topic's round: due again, then unasked (easy to hard), then shakiest."""

    def order(d: Asked):
        if d.progress is None:
            return (1, d.drill.position, 0)
        due_at = d.progress.due_at.timestamp()
        return (0, due_at, d.drill.position) if d.due(now) else (2, d.progress.ease, due_at)

    return sorted(drills, key=order)[:limit]


def pick_mixed_drills(
    topics: Sequence[Sequence[Asked]], limit: int, now: datetime, rng: random.Random
) -> list[Asked]:
    """A round across topics, weakest topics first and one drill from each before
    any gets a second. Unasked drills come in random order, so a first mixed
    round is a fair check of the whole level and not only its easiest questions."""

    def rank(d: Asked):
        stage = 1 if not d.seen else 0 if d.due(now) else 2
        return (stage, rng.random())

    queues = [sorted(ds, key=rank) for ds in topics if ds]
    queues.sort(key=lambda ds: (sum(d.right for d in ds) / len(ds), rng.random()))
    picked: list[Asked] = []
    for turn in range(max(map(len, queues), default=0)):
        picked += [q[turn] for q in queues if turn < len(q)]
        if len(picked) >= limit:
            break
    picked = picked[:limit]
    rng.shuffle(picked)
    return picked


def lesson_drills(
    db: Session, user_id: int, lessons: Sequence[int], limit: int, now: datetime, rng: random.Random
) -> list[Exercise]:
    """Exercises to round off a lesson that has few words of its own. Only from
    lessons the user has learned, so a checkpoint never asks about new grammar."""
    wanted = set(lessons) & units.learned_positions(db, user_id)
    loaded = [(t, ds) for t, ds in _load(db, user_id) if t.lesson in wanted]
    refs = _chapter_refs(db, [t for t, _ in loaded])
    if len(loaded) == 1:
        picked = pick_topic_drills(loaded[0][1], limit, now)
    else:
        picked = pick_mixed_drills([ds for _, ds in loaded], limit, now, rng)
    return [exercises.drill_exercise(d.drill, rng, refs.get(d.drill.topic_id)) for d in picked]


def practice(
    db: Session, user_id: int, slug: str, limit: int, now: datetime, rng: random.Random
) -> list[Exercise] | None:
    """Exercises for one topic, or for every learned topic when slug is "mixed".
    None if there is no such topic."""
    loaded = _load(db, user_id)
    if slug == MIXED:
        learned = units.learned_positions(db, user_id)
        loaded = [(t, ds) for t, ds in loaded if t.lesson is None or t.lesson in learned]
        picked = pick_mixed_drills([ds for _, ds in loaded], limit, now, rng)
    else:
        loaded = [(t, ds) for t, ds in loaded if t.slug == slug]
        if not loaded:
            return None
        picked = pick_topic_drills(loaded[0][1], limit, now)
    refs = _chapter_refs(db, [t for t, _ in loaded])
    return [exercises.drill_exercise(d.drill, rng, refs.get(d.drill.topic_id)) for d in picked]
