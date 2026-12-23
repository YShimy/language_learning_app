"""Conversation practice: missions (role-plays done with Claude in voice mode),
listening dialogues, and the say-it-aloud drill.

All three are opened by choice. Nothing here creates a due review or counts
towards the daily goal, streak or reminders. The one link to the daily session
is indirect: mistakes made in a mission are saved like those of any study
session, and those are reviewed."""

import random
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.importer import apply_import
from app.models import AloudAnswer, Dialogue, Drill, DrillTopic, Mission, Unit, Word
from app.schemas import (
    AloudAnswerIn,
    AloudItem,
    DialogueIn,
    DialogueOut,
    DialogueSummary,
    ImportIn,
    MissionFinished,
    MissionIn,
    MissionOut,
    MissionSummary,
    MistakeIn,
    TalkSaved,
    WordIn,
)


def unlocked_lessons(db: Session) -> set[int]:
    """Learned lessons, plus each checkpoint whose lesson range is all learned."""
    plan = list(db.scalars(select(Unit)))
    learned = {u.position for u in plan if u.learned_at is not None}
    lessons = {u.position for u in plan if u.kind == "lesson"}
    reached = {
        u.position
        for u in plan
        if u.review_from is not None
        and u.review_to is not None
        and lessons & set(range(u.review_from, u.review_to + 1)) <= learned
    }
    return learned | reached


def _save(db: Session, model: type[Mission] | type[Dialogue], data: MissionIn | DialogueIn):
    """Create, or replace the text and keep the learner's history."""
    row = db.scalar(select(model).where(model.slug == data.slug))
    created = row is None
    if row is None:
        row = model(slug=data.slug)
        db.add(row)
    row.lesson, row.title = data.lesson, data.title
    row.content = data.model_dump(exclude={"slug", "lesson", "title"})
    db.commit()
    return TalkSaved(slug=data.slug, created=created)


# --- Missions ----------------------------------------------------------------------


def save_mission(db: Session, data: MissionIn) -> TalkSaved:
    return _save(db, Mission, data)


def _mission_summary(m: Mission, unlocked: set[int]) -> MissionSummary:
    return MissionSummary(
        slug=m.slug,
        lesson=m.lesson,
        title=m.title,
        unlocked=m.lesson in unlocked,
        times_done=m.times_done,
        goals_reached=m.goals_reached,
        goals_total=len(m.content["goals"]),
    )


def list_missions(db: Session) -> list[MissionSummary]:
    unlocked = unlocked_lessons(db)
    rows = db.scalars(select(Mission).order_by(Mission.lesson, Mission.id))
    return [_mission_summary(m, unlocked) for m in rows]


def next_mission(db: Session) -> MissionSummary | None:
    """The one to suggest: of the unlocked missions never done, the latest lesson's,
    because that is the grammar the learner is working on."""
    todo = [m for m in list_missions(db) if m.unlocked and not m.times_done]
    return todo[-1] if todo else None


def mission_prompt(m: Mission) -> str:
    """Self-contained, so the role-play works even if the connector is off."""
    c = m.content
    goals = "\n".join(f"{i}. {g}" for i, g in enumerate(c["goals"], start=1))
    phrases = "\n".join(f"- {p['de']} ({p['en']})" for p in c["phrases"])
    return f"""\
Let's do a spoken German role-play. I'm learning German and have finished lesson {m.lesson} of my \
course. I'll switch to voice mode now.

Mission: {m.title} (slug: {m.slug})
The situation, as told to me ("you" is me): {c["situation"]}
You play: {c["partner"]}

What I have to manage:
{goals}

Phrases I can use:
{phrases}

How to play your part:
- Stay in character and speak only German, at a natural but clear pace. Say one or two short \
sentences, then stop and let me answer.
- Keep to words and grammar a learner at lesson {m.lesson} of an A1-A2 course knows.
- Don't correct me during the role-play. If I'm stuck or say "Hilfe", give me one short hint, \
then go on.
- React to what I really say and add one small surprise. Don't manage my goals for me.
- End it when my goals are done, or when I say "Stopp".

Afterwards, in English: tell me which goals I managed, then my three most useful mistakes (what I \
said, the correct German, a one-line rule). Ignore anything that may just be a mishearing. Then \
call the Deutsch app's finish_mission tool once with slug "{m.slug}", the number of goals I \
managed, one or two sentences of feedback and those mistakes. If you can't use the tool, write \
the mistakes under the heading FEHLER, one per line, as: wrong -> correct -> rule

Start now with: "{c["opener"]}"
"""


def get_mission(db: Session, slug: str) -> MissionOut | None:
    m = db.scalar(select(Mission).where(Mission.slug == slug))
    if m is None:
        return None
    return MissionOut(
        **_mission_summary(m, unlocked_lessons(db)).model_dump(),
        **m.content,
        feedback=m.feedback,
        prompt=mission_prompt(m),
    )


def finish_mission(
    db: Session,
    slug: str,
    now: datetime,
    goals_reached: int | None = None,
    feedback: str | None = None,
    mistakes: Sequence[MistakeIn] = (),
    words: Sequence[WordIn] = (),
) -> MissionFinished | None:
    """Record one play-through and save its mistakes and words for review."""
    m = db.scalar(select(Mission).where(Mission.slug == slug).with_for_update())
    if m is None:
        return None
    m.times_done += 1
    m.last_done_at = now
    if goals_reached is not None:
        m.goals_reached = min(goals_reached, len(m.content["goals"]))
    if feedback:
        m.feedback = feedback
    # apply_import commits, so the play-through and its mistakes are saved together.
    saved = apply_import(db, ImportIn(words=list(words), mistakes=list(mistakes)))
    return MissionFinished(slug=slug, times_done=m.times_done, saved=saved)


# --- Listening dialogues -------------------------------------------------------------


def save_dialogue(db: Session, data: DialogueIn) -> TalkSaved:
    return _save(db, Dialogue, data)


def _dialogue_summary(d: Dialogue, unlocked: set[int]) -> DialogueSummary:
    return DialogueSummary(
        slug=d.slug,
        lesson=d.lesson,
        title=d.title,
        unlocked=d.lesson in unlocked,
        times_done=d.times_done,
        last_correct=d.last_correct,
        questions_total=len(d.content["questions"]),
    )


def list_dialogues(db: Session) -> list[DialogueSummary]:
    unlocked = unlocked_lessons(db)
    rows = db.scalars(select(Dialogue).order_by(Dialogue.lesson, Dialogue.id))
    return [_dialogue_summary(d, unlocked) for d in rows]


def get_dialogue(db: Session, slug: str) -> DialogueOut | None:
    d = db.scalar(select(Dialogue).where(Dialogue.slug == slug))
    if d is None:
        return None
    return DialogueOut(**_dialogue_summary(d, unlocked_lessons(db)).model_dump(), **d.content)


def record_dialogue(db: Session, slug: str, correct: int, now: datetime) -> DialogueSummary | None:
    d = db.scalar(select(Dialogue).where(Dialogue.slug == slug).with_for_update())
    if d is None:
        return None
    d.times_done += 1
    d.last_done_at = now
    d.last_correct = min(correct, len(d.content["questions"]))
    db.commit()
    return _dialogue_summary(d, unlocked_lessons(db))


# --- Say it aloud ---------------------------------------------------------------------

MAX_WORDS = 12  # longer sentences are reading exercises, not speaking ones
SAYABLE_DRILLS = {"translate", "reorder"}  # English prompt, whole German sentence as answer


def seconds_for(answer: str) -> int:
    """Time to think and say it: tight enough that you can't translate word by word."""
    return min(12, 4 + round(0.6 * len(answer.split())))


def _candidates(db: Session, learned: set[int]) -> list[AloudItem]:
    """Every sentence the learner should be able to say: examples of known words,
    and the whole-sentence exercises of learned grammar topics."""
    found: list[AloudItem] = []
    seen: set[str] = set()

    def add(kind: str, item_id: int, prompt: str, answer: str) -> None:
        n = len(answer.split())
        if 2 <= n <= MAX_WORDS and answer not in seen:
            seen.add(answer)
            found.append(
                AloudItem(
                    kind=kind,
                    id=item_id,
                    prompt=prompt,
                    answer=answer,
                    seconds=seconds_for(answer),
                )
            )

    for w in db.scalars(
        select(Word)
        .where(Word.example.is_not(None), Word.example_translation.is_not(None))
        .order_by(Word.id)
    ):
        add("word", w.id, w.example_translation, w.example)
    for d, lesson in db.execute(
        select(Drill, DrillTopic.lesson)
        .join(DrillTopic, Drill.topic_id == DrillTopic.id)
        .order_by(Drill.id)
    ):
        if d.content["type"] in SAYABLE_DRILLS and (lesson is None or lesson in learned):
            add("drill", d.id, d.content["prompt"], d.content["answer"])
    return found


def aloud_round(db: Session, limit: int, rng: random.Random) -> list[AloudItem]:
    """What was missed or nearly right last time (oldest first), then sentences
    never said, then those said well the fewest times in a row."""
    answers = {(a.item_kind, a.item_id): a for a in db.scalars(select(AloudAnswer))}

    def order(item: AloudItem):
        a = answers.get((item.kind, item.id))
        if a is None:
            return (1, 0, rng.random())
        if a.rating != "said":
            return (0, 0, a.answered_at.timestamp())
        return (2, a.streak, a.answered_at.timestamp())

    picked = sorted(_candidates(db, unlocked_lessons(db)), key=order)[:limit]
    rng.shuffle(picked)
    return picked


def record_aloud(db: Session, answers: Sequence[AloudAnswerIn], now: datetime) -> None:
    for a in answers:
        row = db.get(AloudAnswer, (a.kind, a.id))
        if row is None:
            row = AloudAnswer(item_kind=a.kind, item_id=a.id, streak=0)
            db.add(row)
        row.rating = a.rating
        row.streak = row.streak + 1 if a.rating == "said" else 0
        row.answered_at = now
    db.commit()
