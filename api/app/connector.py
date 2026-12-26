"""MCP server for the Claude custom connector (Phase 2).

Claude calls these tools from the Deutsch project: ``get_today_plan`` at the
start of a session, ``save_session`` at the end. Mounted at ``/mcp`` by
app.main, behind the same Bearer-key middleware as the REST API.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field
from sqlalchemy.orm import Session, sessionmaker
from starlette.applications import Starlette

from app import drills, grammar, service, talk, units
from app.accounts import owner_id
from app.db import get_engine
from app.importer import apply_import
from app.schemas import (
    ChapterIn,
    ChapterSaved,
    ChapterSummary,
    DialogueIn,
    DrillTopicIn,
    DrillTopicSaved,
    ImportIn,
    ImportResult,
    MissionFinished,
    MissionIn,
    MissionOut,
    MistakeIn,
    ReviewCard,
    TalkSaved,
    UnitIn,
    UnitSummary,
    WordIn,
)

mcp = MCPServer(
    "deutsch",
    instructions=(
        "Personal German study log and course. The app holds the learner's course plan "
        "(levels, units, lessons 1-74, Pre-A1 to A2.2) and which lessons are learned; "
        "get_course lists it. Call get_today_plan at the start of a study session and quiz "
        "the learner on its due items first. At the end, call save_session once with every "
        "new word (article, plural, English translation) and every mistake (learner's "
        "version, correct version, one-line rule, and the `chapter` slug that explains it). "
        "New lessons are learned in the app: get_today_plan's `next_to_prepare` names the "
        "next lesson to write. Prepare it with save_grammar_chapter (lesson = its number) "
        "if it has grammar, save_grammar_practice with exercises for that grammar, "
        "save_unit (position = its number) with its new words, then save_mission and "
        "save_dialogue with a role-play and a listening dialogue for its topic. "
        "When the learner asks for a conversation mission, call get_mission and follow its "
        "`prompt`; when the role-play ends, call finish_mission once with the mistakes. "
        "Write only grammar the course has taught up to that lesson."
    ),
)


@contextmanager
def _db() -> Iterator[tuple[Session, int]]:
    """A session, and whose data the tools read and write: always the owner's.
    Only the owner has the connector key; other users have no Claude connection."""
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as session:
        yield session, owner_id(session)


@mcp.tool()
def get_today_plan() -> dict:
    """What to focus on today: due review count, up to 10 due items, and the
    learner's most frequent mistakes. Call this first in every study session."""
    with _db() as (db, me):
        stats = service.stats(db, me)
        due = service.due_cards(db, me, 10)
        weak = service.weak_mistakes(db, me, 5)
        today = service.progress(db, me, 1)
        mission = talk.next_mission(db, me)
        return {
            "due_now": stats.due_now,
            "known_words": stats.words,
            "logged_mistakes": stats.mistakes,
            "reviews_done_today": sum(d["reviews"] for d in today),
            "due_items": [c.model_dump() for c in due],
            "next_to_prepare": _lesson_brief(units.next_to_prepare(db, me)),
            "lessons_ready_to_learn": [
                {"position": u.position, "title": u.title, "words": u.words}
                for u in units.list_units(db, me)
                if u.status == "ready"
            ],
            "lessons_learned_in_app": [
                {
                    "position": u.position,
                    "title": u.title,
                    "learned_at": done.learned_at.isoformat(),
                }
                for u, done in units.learned_in_app(db, me)
            ],
            "frequent_mistakes": [
                {"wrong": m.wrong, "correct": m.correct, "rule": m.rule, "times": m.times_seen}
                for m in weak
            ],
            "weak_grammar_topics": drills.weak_topics(db, me, service.now()),
            "suggested_mission": mission.model_dump() if mission else None,
        }


@mcp.tool()
def get_due_reviews(limit: Annotated[int, Field(ge=1, le=100)] = 20) -> list[ReviewCard]:
    """Words and mistakes due for spaced-repetition review now, oldest first.
    Words: front is English, back is the German. Mistakes: front is the wrong
    sentence, back is the correction, note is the rule."""
    with _db() as (db, me):
        return service.due_cards(db, me, limit)


@mcp.tool()
def save_session(
    words: list[WordIn] | None = None,
    mistakes: list[MistakeIn] | None = None,
) -> ImportResult:
    """Save a study session's new vocabulary and the learner's mistakes. Safe to
    repeat: an existing word is updated, not duplicated; a mistake already
    logged is counted as made again and scheduled for review now.
    Give each word its type in `pos` (noun, verb, adj, adv, pron, num, phrase,
    other) so the vocab book groups it.
    For nouns give article (der/die/das) and lemma separately, e.g.
    article="der", lemma="Vater", plural="Väter", translation="father"."""
    data = ImportIn(words=words or [], mistakes=mistakes or [])
    with _db() as (db, me):
        return apply_import(db, me, data)


@mcp.tool()
def save_grammar_chapter(chapter: ChapterIn) -> ChapterSaved:
    """Create or replace one chapter of the learner's grammar book (matched by
    slug, so saving the same slug again updates it). Content is a list of typed
    blocks: decision (a question flow answering WHEN to use a case), rule, table,
    cue (mnemonic/warning/tip) and example (German sentence, English, and the
    highlighted words). `when_to_use` is required and must say how to decide
    between cases. Include at least one example block. Cover only grammar the
    learner's course has already taught."""
    with _db() as (db, me):
        return grammar.save_chapter(db, me, chapter)


@mcp.tool()
def save_grammar_practice(topic: DrillTopicIn) -> DrillTopicSaved:
    """Create or replace one topic of the app's grammar practice (matched by
    slug): the rule in brief (1-4 blocks, as in save_grammar_chapter) and 10-15
    exercises ordered easy to hard, mixing the types: fill_choose, fill_type,
    reorder, fix_type (correct a typical mistake) and translate. Answers are
    judged strictly on endings, so put every other correct answer in `accept`.
    `lesson` is the lesson by which all of this grammar was taught. Use words the
    learner knows. Saving again keeps the progress of unchanged exercises and
    deletes the ones left out."""
    with _db() as (db, me):
        return drills.save_topic(db, topic)


def _lesson_brief(unit) -> dict | None:
    if unit is None:
        return None
    return {
        "position": unit.position,
        "title": unit.title,
        "level": unit.level,
        "unit": unit.unit_title,
        "grammar": unit.grammar,
        "goals": unit.goals,
    }


@mcp.tool()
def get_course() -> list[UnitSummary]:
    """The whole course plan in order: each lesson's level, unit, title, grammar
    focus, goals, status (planned = not written yet, ready = words staged,
    learned, review = checkpoint), word count and grammar chapter slug (null if
    it has none yet). Use it to see which lessons still need a chapter."""
    with _db() as (db, me):
        return units.list_units(db, me)


@mcp.tool()
def save_unit(unit: UnitIn) -> UnitSummary:
    """Stage a lesson's new words (about 12-20, none the learner already knows:
    check with search_words) so the learner studies them in the app. Give each
    word an example sentence with its translation, and `cloze` = the exact word
    form used in the example. position = the lesson number from the course plan;
    title is only needed for a lesson outside the plan. The words are NOT added
    to the review pool until the learner learns the lesson in the app, so do not
    also list them in save_session. Saving again replaces the staged words; once
    somebody has learned the lesson it only adds new words and corrects the ones
    that are there. The course is shared, so this also works for a lesson the
    owner already learned: other learners start from lesson 1."""
    with _db() as (db, me):
        try:
            return units.save_unit(db, me, unit)
        except units.UnitError as err:
            raise ValueError(str(err)) from err


@mcp.tool()
def list_grammar_chapters() -> list[ChapterSummary]:
    """The grammar chapters already in the book (slug, lesson, title), so you
    update an existing chapter instead of duplicating it."""
    with _db() as (db, me):
        return grammar.list_chapters(db, me)


@mcp.tool()
def search_words(query: str = "", limit: Annotated[int, Field(ge=1, le=500)] = 50) -> list[dict]:
    """Search the learner's vocabulary (German or English, substring match).
    Use it to check whether a word is already known before teaching it."""
    with _db() as (db, me):
        return [
            {
                "article": w.article,
                "lemma": w.lemma,
                "plural": w.plural,
                "translation": w.translation,
            }
            for w in service.search_words(db, me, query or None, limit)
        ]


@mcp.tool()
def get_progress(days: Annotated[int, Field(ge=1, le=90)] = 7) -> dict:
    """Reviews per day and how many passed, for a weekly check-in."""
    with _db() as (db, me):
        stats = service.stats(db, me)
        goal = service.progress_snapshot(db, me)
        return {
            "streak_days": goal["streak"],
            "best_streak": goal["best_streak"],
            "today_answers": goal["today"]["done"],
            "daily_goal": goal["today"]["goal"],
            "goal_met_today": goal["today"]["met"],
            "known_words": stats.words,
            "logged_mistakes": stats.mistakes,
            "due_now": stats.due_now,
            "days": service.progress(db, me, days),
        }


@mcp.tool()
def get_mission(
    slug: str | None = None,
    lesson: Annotated[int | None, Field(ge=1, le=200)] = None,
) -> MissionOut:
    """A conversation mission: a spoken role-play with goals and useful phrases.
    Give the slug, or a lesson number, or neither for the suggested next one.
    Then follow its `prompt` as the learner's instructions for the role-play."""
    with _db() as (db, me):
        if slug is None and lesson is not None:
            slug = next((m.slug for m in talk.list_missions(db, me) if m.lesson == lesson), None)
            if slug is None:
                raise ValueError(
                    f"Lesson {lesson} has no mission yet. Write one with save_mission."
                )
        elif slug is None:
            suggested = talk.next_mission(db, me)
            if suggested is None:
                raise ValueError("Every mission is done. Ask which lesson to repeat.")
            slug = suggested.slug
        mission = talk.get_mission(db, me, slug)
        if mission is None:
            raise ValueError(f"No mission {slug!r}.")
        return mission


@mcp.tool()
def finish_mission(
    slug: str,
    goals_reached: Annotated[int, Field(ge=0, le=6)],
    feedback: Annotated[str, Field(max_length=600)],
    mistakes: list[MistakeIn] | None = None,
    words: list[WordIn] | None = None,
) -> MissionFinished:
    """Report a finished conversation mission, once per play-through: how many
    goals the learner managed, one or two sentences of feedback in English, and
    the most useful mistakes (what they said, the correct German, a one-line
    rule). Mistakes and words go into the learner's reviews, so do not also send
    them with save_session. Leave out anything that may be a mishearing."""
    with _db() as (db, me):
        done = talk.finish_mission(
            db, me, slug, service.now(), goals_reached, feedback, mistakes or [], words or []
        )
        if done is None:
            raise ValueError(f"No mission {slug!r}. get_mission shows the right slug.")
        return done


@mcp.tool()
def save_mission(mission: MissionIn) -> TalkSaved:
    """Create or replace a lesson's conversation mission (matched by slug): an
    everyday situation that needs the lesson's grammar, who you play, your first
    German line, 2-6 goals and 3-10 useful phrases. Use only grammar taught up to
    that lesson."""
    with _db() as (db, me):
        return talk.save_mission(db, mission)


@mcp.tool()
def save_dialogue(dialogue: DialogueIn) -> TalkSaved:
    """Create or replace a listening dialogue for a lesson (matched by slug): two
    speakers, 8-14 short natural lines with English, and 3-4 multiple-choice
    questions in English about details the learner has to hear. The setting must
    not give the answers away. Use only grammar taught up to that lesson."""
    with _db() as (db, me):
        return talk.save_dialogue(db, dialogue)


def build_app(public_host: str) -> Starlette:
    return mcp.streamable_http_app(
        streamable_http_path="/",
        # Stateless: a free host restarts the process after idling, and any
        # session kept in memory would be lost (see spike/README.md).
        stateless_http=True,
        host="0.0.0.0",
        # DNS-rebinding protection: only requests addressed to our own host.
        transport_security=TransportSecuritySettings(
            allowed_hosts=[public_host, f"{public_host}:*"],
            allowed_origins=[f"https://{public_host}"],
        ),
    )
