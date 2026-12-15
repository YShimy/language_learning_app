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

from app import grammar, service, units
from app.db import get_engine
from app.importer import apply_import
from app.schemas import (
    ChapterIn,
    ChapterSaved,
    ChapterSummary,
    ImportIn,
    ImportResult,
    MistakeIn,
    ReviewCard,
    UnitIn,
    UnitSummary,
    WordIn,
)

mcp = MCPServer(
    "deutsch",
    instructions=(
        "Personal German study log. Call get_today_plan at the start of a study session "
        "and quiz the learner on its due items first. At the end, call save_session once "
        "with every new word (article, plural, English translation) and every mistake "
        "(learner's version, correct version, one-line rule). "
        "To prepare a lesson's NEW words for the learner to study in the app instead of "
        "teaching them in chat, call save_unit (position = lesson number); get_today_plan "
        "reports which units the learner has since learned in the app. "
        "To write a grammar chapter for the learner's grammar book, call "
        "list_grammar_chapters first, then save_grammar_chapter; give a mistake's "
        "`chapter` slug in save_session to link it to its chapter. "
        "This log stores no course level or lesson position: take those from the "
        "project's own lesson notes, never infer a level from this log."
    ),
)


@contextmanager
def _db() -> Iterator[Session]:
    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as session:
        yield session


@mcp.tool()
def get_today_plan() -> dict:
    """What to focus on today: due review count, up to 10 due items, and the
    learner's most frequent mistakes. Call this first in every study session."""
    with _db() as db:
        stats = service.stats(db)
        due = service.due_cards(db, 10)
        weak = service.weak_mistakes(db, 5)
        today = service.progress(db, 1)
        return {
            "due_now": stats.due_now,
            "known_words": stats.words,
            "logged_mistakes": stats.mistakes,
            "reviews_done_today": sum(d["reviews"] for d in today),
            "due_items": [c.model_dump() for c in due],
            "units_waiting": [u.model_dump() for u in units.list_units(db) if not u.learned],
            "units_learned_in_app": [
                {"position": u.position, "title": u.title, "learned_at": u.learned_at.isoformat()}
                for u in units.learned_in_app(db)
            ],
            "frequent_mistakes": [
                {"wrong": m.wrong, "correct": m.correct, "rule": m.rule, "times": m.times_seen}
                for m in weak
            ],
        }


@mcp.tool()
def get_due_reviews(limit: Annotated[int, Field(ge=1, le=100)] = 20) -> list[ReviewCard]:
    """Words and mistakes due for spaced-repetition review now, oldest first.
    Words: front is English, back is the German. Mistakes: front is the wrong
    sentence, back is the correction, note is the rule."""
    with _db() as db:
        return service.due_cards(db, limit)


@mcp.tool()
def save_session(
    words: list[WordIn] | None = None,
    mistakes: list[MistakeIn] | None = None,
) -> ImportResult:
    """Save a study session's new vocabulary and the learner's mistakes. Safe to
    repeat: an existing word is updated, not duplicated; a mistake already
    logged is counted as made again and scheduled for review now.
    For nouns give article (der/die/das) and lemma separately, e.g.
    article="der", lemma="Vater", plural="Väter", translation="father"."""
    data = ImportIn(words=words or [], mistakes=mistakes or [])
    with _db() as db:
        return apply_import(db, data)


@mcp.tool()
def save_grammar_chapter(chapter: ChapterIn) -> ChapterSaved:
    """Create or replace one chapter of the learner's grammar book (matched by
    slug, so saving the same slug again updates it). Content is a list of typed
    blocks: decision (a question flow answering WHEN to use a case), rule, table,
    cue (mnemonic/warning/tip) and example (German sentence, English, and the
    highlighted words). `when_to_use` is required and must say how to decide
    between cases. Include at least one example block. Cover only grammar the
    learner's course has already taught."""
    with _db() as db:
        return grammar.save_chapter(db, chapter)


@mcp.tool()
def save_unit(unit: UnitIn) -> UnitSummary:
    """Stage a lesson's new words so the learner can study them in the app.
    The words are NOT added to the review pool until the learner learns the
    unit there, so do not also list them in save_session. Saving the same
    position again replaces its words, unless the unit was already learned."""
    with _db() as db:
        try:
            return units.save_unit(db, unit)
        except units.UnitLearnedError as err:
            raise ValueError(str(err)) from err


@mcp.tool()
def list_grammar_chapters() -> list[ChapterSummary]:
    """The grammar chapters already in the book (slug, lesson, title), so you
    update an existing chapter instead of duplicating it."""
    with _db() as db:
        return grammar.list_chapters(db)


@mcp.tool()
def search_words(query: str = "", limit: Annotated[int, Field(ge=1, le=500)] = 50) -> list[dict]:
    """Search the learner's vocabulary (German or English, substring match).
    Use it to check whether a word is already known before teaching it."""
    with _db() as db:
        return [
            {
                "article": w.article,
                "lemma": w.lemma,
                "plural": w.plural,
                "translation": w.translation,
            }
            for w in service.search_words(db, query or None, limit)
        ]


@mcp.tool()
def get_progress(days: Annotated[int, Field(ge=1, le=90)] = 7) -> dict:
    """Reviews per day and how many passed, for a weekly check-in."""
    with _db() as db:
        stats = service.stats(db)
        goal = service.progress_snapshot(db)
        return {
            "streak_days": goal["streak"],
            "best_streak": goal["best_streak"],
            "today_answers": goal["today"]["done"],
            "daily_goal": goal["today"]["goal"],
            "goal_met_today": goal["today"]["met"],
            "known_words": stats.words,
            "logged_mistakes": stats.mistakes,
            "due_now": stats.due_now,
            "days": service.progress(db, days),
        }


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
