import random
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import drills, exercises, grammar, push, service, talk, tts, units
from app import progress as goal
from app.config import Settings, get_settings, vapid_subject_ok
from app.db import get_session
from app.importer import apply_import, parse_text
from app.models import Mistake, PushSubscription, Word
from app.schemas import (
    AloudAnswersIn,
    AloudItem,
    ChapterIn,
    ChapterOut,
    ChapterSaved,
    ChapterSummary,
    DialogueIn,
    DialogueOut,
    DialogueResultIn,
    DialogueSummary,
    DrillTopicIn,
    DrillTopicOut,
    DrillTopicSaved,
    DrillTopicSummary,
    EndpointIn,
    GradeIn,
    GradeOut,
    ImportIn,
    ImportResult,
    ItemKind,
    MissionFinished,
    MissionIn,
    MissionOut,
    MissionSummary,
    MistakeOut,
    ProgressOut,
    PushSubscriptionIn,
    ReminderRun,
    ResultsIn,
    ResultsOut,
    ReviewCard,
    SessionOut,
    SettingsIn,
    StarIn,
    Stats,
    TalkSaved,
    UnitIn,
    UnitLearned,
    UnitOut,
    UnitSummary,
    VocabOut,
)

router = APIRouter(prefix="/api")
DbSession = Annotated[Session, Depends(get_session)]
MODELS = service.MODELS


@router.get("/reviews/due", response_model=list[ReviewCard])
def due_reviews(db: DbSession, limit: int = Query(20, ge=1, le=100)):
    return service.due_cards(db, limit)


@router.post("/reviews/{kind}/{item_id}", response_model=GradeOut)
def grade_review(kind: ItemKind, item_id: int, body: GradeIn, db: DbSession):
    item = db.get(MODELS[kind], item_id, with_for_update=True)
    if item is None:
        raise HTTPException(404, f"{kind} {item_id} not found")

    service.apply_grade(db, kind, item, body.grade)
    db.commit()
    return GradeOut(
        kind=kind,
        id=item_id,
        interval_days=item.interval_days,
        ease=item.ease,
        due_at=item.due_at.isoformat(),
    )


@router.get("/session", response_model=SessionOut)
def session(
    db: DbSession,
    limit: int = Query(20, ge=1, le=50),
    extra: bool = False,
    topic: str | None = Query(None, max_length=100),
    chapter: str | None = Query(None, max_length=80),
    lesson: int | None = Query(None, ge=1, le=200),
    drill: str | None = Query(None, max_length=80),
):
    """A varied exercise session. ``extra=true`` serves the shakiest items even
    when nothing is due ("keep going"); ``topic`` practises one lesson's words;
    ``chapter`` practises the mistakes linked to one grammar chapter; ``lesson``
    revises one lesson of the course (a checkpoint revises its whole range);
    ``drill`` practises one grammar topic, or all learned ones with "mixed"."""
    t = service.now()
    due_total = service.stats(db).due_now
    if drill is not None:
        built = drills.practice(db, drill, limit, t, random.Random())
        if built is None:
            raise HTTPException(404, "No such grammar topic")
        return SessionOut(exercises=built, due_total=due_total)
    if lesson is not None:
        words, mistakes = units.lesson_items(db, lesson, limit)
    elif chapter:
        words, mistakes = [], grammar.chapter_mistakes(db, chapter, limit)
    elif extra or topic:
        words, mistakes = service.practice_items(db, limit, topic)
    else:
        words = list(
            db.scalars(select(Word).where(Word.due_at <= t).order_by(Word.due_at).limit(limit))
        )
        mistakes = list(
            db.scalars(
                select(Mistake).where(Mistake.due_at <= t).order_by(Mistake.due_at).limit(limit)
            )
        )
        # Keep the oldest `limit` due items overall, as the flashcard queue does.
        keep = sorted([*words, *mistakes], key=lambda i: i.due_at)[:limit]
        words = [i for i in keep if isinstance(i, Word)]
        mistakes = [i for i in keep if isinstance(i, Mistake)]
    pool = list(db.scalars(select(Word)))
    refs = grammar.chapter_refs(db, mistakes)
    built = exercises.build_session(words, mistakes, pool, random.Random(), refs)
    return SessionOut(exercises=built, due_total=due_total)


@router.post("/session/results", response_model=ResultsOut)
def session_results(body: ResultsIn, db: DbSession):
    """Grade items from an exercise session. Only the first result for an item
    in this request counts, so a retry inside a session can't double-grade."""
    graded = missing = 0
    seen: set[tuple[str, int]] = set()
    for r in body.results:
        if (r.kind, r.id) in seen:
            continue
        seen.add((r.kind, r.id))
        item = db.get(service.GRADED[r.kind], r.id, with_for_update=True)
        if item is None:
            missing += 1
            continue
        grade = exercises.grade_for(r.outcome, r.production)
        service.apply_grade(db, r.kind, item, grade, r.exercise_type, r.outcome)
        graded += 1
    goal.record(db, graded, service.now())
    db.commit()
    return ResultsOut(graded=graded, missing=missing, progress=service.progress_snapshot(db))


@router.get("/progress", response_model=ProgressOut)
def get_progress(db: DbSession):
    data = service.progress_snapshot(db)
    db.commit()  # the settings row may have just been created
    return data


@router.put("/settings", response_model=ProgressOut)
def put_settings(body: SettingsIn, db: DbSession):
    settings = goal.get_settings_row(db)
    if body.timezone is not None:
        settings.timezone = body.timezone
    if body.streak_reminder_hour is not None:
        settings.streak_reminder_hour = body.streak_reminder_hour
    if body.daily_goal is not None:
        goal.set_goal(db, body.daily_goal, service.now())
    db.commit()
    return service.progress_snapshot(db)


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


@router.get("/words", response_model=list[VocabOut])
def list_words(db: DbSession, q: str | None = None, limit: int = Query(500, ge=1, le=1000)):
    return service.vocab(db, q, limit)


@router.put("/words/{word_id}/star", status_code=204)
def star_word(word_id: int, body: StarIn, db: DbSession):
    word = db.get(Word, word_id)
    if word is None:
        raise HTTPException(404, f"word {word_id} not found")
    word.starred = body.starred
    db.commit()


@router.get("/mistakes", response_model=list[MistakeOut])
def list_mistakes(db: DbSession, limit: int = Query(200, ge=1, le=1000)):
    stmt = select(Mistake).order_by(Mistake.times_seen.desc(), Mistake.id.desc()).limit(limit)
    return db.scalars(stmt).all()


@router.get("/stats", response_model=Stats)
def stats(db: DbSession):
    return service.stats(db)


# --- Push reminders -----------------------------------------------------------


def _push_settings() -> Settings:
    settings = get_settings()
    if not settings.push_enabled:
        raise HTTPException(503, "push reminders are not configured (VAPID_* env vars)")
    if not vapid_subject_ok(settings.vapid_subject):
        raise HTTPException(
            503,
            "VAPID_SUBJECT must be mailto:you@example.com or an https origin like https://example.com",
        )
    return settings


@router.get("/push/public-key")
def push_public_key():
    return {"public_key": _push_settings().vapid_public_key}


@router.post("/push/subscribe", status_code=204)
def push_subscribe(body: PushSubscriptionIn, db: DbSession):
    _push_settings()
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if sub is None:
        sub = PushSubscription(endpoint=body.endpoint)
        db.add(sub)
    sub.p256dh, sub.auth = body.keys.p256dh, body.keys.auth
    sub.timezone, sub.reminder_hour = body.timezone, body.reminder_hour
    db.commit()


@router.post("/push/unsubscribe", status_code=204)
def push_unsubscribe(body: EndpointIn, db: DbSession):
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if sub is not None:
        db.delete(sub)
        db.commit()


@router.post("/push/send-reminders", response_model=ReminderRun)
def push_send_reminders(db: DbSession):
    """Called hourly by a scheduler. Safe to call any number of times."""
    return push.send_reminders(db, _push_settings(), service.now())


@router.get("/grammar", response_model=list[ChapterSummary])
def list_grammar(db: DbSession):
    return grammar.list_chapters(db)


@router.get("/grammar/{slug}", response_model=ChapterOut)
def get_grammar(slug: str, db: DbSession):
    chapter = grammar.get_chapter(db, slug)
    if chapter is None:
        raise HTTPException(404, "No such chapter")
    return chapter


@router.put("/grammar/{slug}", response_model=ChapterSaved)
def put_grammar(slug: str, body: ChapterIn, db: DbSession):
    if body.slug != slug:
        raise HTTPException(422, "Slug in the URL and in the body must match")
    return grammar.save_chapter(db, body)


@router.get("/drills", response_model=list[DrillTopicSummary])
def list_drill_topics(db: DbSession):
    return drills.list_topics(db, service.now())


@router.get("/drills/{slug}", response_model=DrillTopicOut)
def get_drill_topic(slug: str, db: DbSession):
    topic = drills.get_topic(db, slug, service.now())
    if topic is None:
        raise HTTPException(404, "No such grammar topic")
    return topic


@router.put("/drills/{slug}", response_model=DrillTopicSaved)
def put_drill_topic(slug: str, body: DrillTopicIn, db: DbSession):
    if body.slug != slug:
        raise HTTPException(422, "Slug in the URL and in the body must match")
    return drills.save_topic(db, body)


@router.get("/units", response_model=list[UnitSummary])
def list_units(db: DbSession):
    return units.list_units(db)


@router.get("/units/{unit_id}", response_model=UnitOut)
def get_unit(unit_id: int, db: DbSession):
    unit = units.get_unit(db, unit_id)
    if unit is None:
        raise HTTPException(404, "No such unit")
    return unit


@router.put("/units", response_model=UnitSummary)
def put_unit(body: UnitIn, db: DbSession):
    try:
        return units.save_unit(db, body)
    except units.UnitError as err:
        raise HTTPException(409, str(err)) from err


@router.post("/units/{unit_id}/learn", response_model=UnitLearned)
def learn_unit(unit_id: int, db: DbSession):
    try:
        done = units.learn_unit(db, unit_id)
    except units.UnitError as err:
        raise HTTPException(409, str(err)) from err
    if done is None:
        raise HTTPException(404, "No such unit")
    return done


# --- Conversation practice (opened by choice, never part of the daily session) ----


@router.get("/missions", response_model=list[MissionSummary])
def list_missions(db: DbSession):
    return talk.list_missions(db)


@router.get("/missions/{slug}", response_model=MissionOut)
def get_mission(slug: str, db: DbSession):
    mission = talk.get_mission(db, slug)
    if mission is None:
        raise HTTPException(404, "No such mission")
    return mission


@router.put("/missions/{slug}", response_model=TalkSaved)
def put_mission(slug: str, body: MissionIn, db: DbSession):
    if body.slug != slug:
        raise HTTPException(422, "Slug in the URL and in the body must match")
    return talk.save_mission(db, body)


@router.post("/missions/{slug}/done", response_model=MissionFinished)
def mission_done(slug: str, db: DbSession):
    """Marked done by hand, for when Claude could not report it."""
    done = talk.finish_mission(db, slug, service.now())
    if done is None:
        raise HTTPException(404, "No such mission")
    return done


@router.get("/dialogues", response_model=list[DialogueSummary])
def list_dialogues(db: DbSession):
    return talk.list_dialogues(db)


@router.get("/dialogues/{slug}", response_model=DialogueOut)
def get_dialogue(slug: str, db: DbSession):
    dialogue = talk.get_dialogue(db, slug)
    if dialogue is None:
        raise HTTPException(404, "No such dialogue")
    return dialogue


@router.put("/dialogues/{slug}", response_model=TalkSaved)
def put_dialogue(slug: str, body: DialogueIn, db: DbSession):
    if body.slug != slug:
        raise HTTPException(422, "Slug in the URL and in the body must match")
    return talk.save_dialogue(db, body)


@router.post("/dialogues/{slug}/result", response_model=DialogueSummary)
def dialogue_result(slug: str, body: DialogueResultIn, db: DbSession):
    done = talk.record_dialogue(db, slug, body.correct, service.now())
    if done is None:
        raise HTTPException(404, "No such dialogue")
    return done


@router.get("/aloud", response_model=list[AloudItem])
def aloud_round(db: DbSession, limit: int = Query(10, ge=1, le=50)):
    return talk.aloud_round(db, limit, random.Random())


@router.post("/aloud/answers", status_code=204)
def aloud_answers(body: AloudAnswersIn, db: DbSession):
    talk.record_aloud(db, body.answers, service.now())


class TtsIn(BaseModel):
    text: str = Field(min_length=1, max_length=tts.MAX_CHARS)
    gender: Literal["female", "male"] = "female"
    rate: float = Field(1.0, ge=0.5, le=1.5)


@router.get("/tts/status")
def tts_status(settings: Annotated[Settings, Depends(get_settings)]):
    """Whether the natural voice is set up. The app asks once, then picks it or
    the phone's own voice."""
    return {"enabled": settings.tts_enabled}


@router.post("/tts", response_class=Response, responses={200: {"content": {"audio/mpeg": {}}}})
def speak(body: TtsIn, db: DbSession, settings: Annotated[Settings, Depends(get_settings)]):
    """German speech as MP3 from the natural voice, synthesised once and cached."""
    try:
        clip = tts.synthesize(db, settings, body.text, body.gender, body.rate)
    except tts.TtsError as e:
        raise HTTPException(e.status, e.detail) from None
    return Response(
        clip.audio,
        media_type="audio/mpeg",
        headers={
            "X-Tts-Rate-Applied": "1" if clip.rate_applied else "0",
            "X-Tts-Cached": "1" if clip.cached else "0",
        },
    )
