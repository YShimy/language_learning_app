"""Turn pasted lesson summaries into words and mistakes, and upsert them.

Text format (sections can come in any order; any other text is ignored, so a
whole lesson report can be pasted as is):

    WORTSCHATZ
    der Vater, die Väter = father | Mein Vater ist Lehrer.
    fahren = to drive
    FEHLER
    - "Ich habe [ein] Bruder." -> Ich habe einen Bruder. -> Masculine accusative: ein → einen.

A line in capitals (e.g. ``MY SENTENCES``) ends the current section.
"""

import re
from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import GrammarChapter, Mistake, Word
from app.schemas import ImportIn, ImportResult, MistakeIn, SkippedLine, WordIn

HEADER = re.compile(r"^[A-ZÄÖÜ][A-ZÄÖÜß ]{2,}\b")
ARTICLES = ("der", "die", "das")


def parse_text(text: str) -> tuple[list[WordIn], list[MistakeIn], list[SkippedLine]]:
    words: list[WordIn] = []
    mistakes: list[MistakeIn] = []
    skipped: list[SkippedLine] = []
    section: str | None = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        header = HEADER.match(line)
        if header:
            name = header.group(0).strip()
            section = name if name in ("WORTSCHATZ", "FEHLER") else None
            continue
        if section is None:
            continue
        line = line.removeprefix("- ").removeprefix("• ").strip()
        try:
            if section == "WORTSCHATZ":
                words.append(parse_word(line))
            else:
                mistakes.append(parse_mistake(line))
        except (ValueError, ValidationError) as exc:
            skipped.append(SkippedLine(line=line, reason=_reason(exc)))

    return words, mistakes, skipped


def parse_word(line: str) -> WordIn:
    german, sep, rest = line.partition("=")
    if not sep:
        raise ValueError("expected 'German = English'")
    translation, _, example = rest.partition("|")

    head, _, plural = german.partition(",")
    parts = head.split(maxsplit=1)
    article = None
    if len(parts) == 2 and parts[0].lower() in ARTICLES:
        article, lemma = parts[0].lower(), parts[1]
    else:
        lemma = head

    plural = plural.strip()
    if plural.lower().startswith("die "):
        plural = plural[4:]

    return WordIn(
        article=article,
        lemma=lemma.strip(),
        plural=plural or None,
        translation=translation.strip(),
        example=example.strip() or None,
    )


def parse_mistake(line: str) -> MistakeIn:
    # Split on " -> " only: rules often contain "→" themselves (ein → einen).
    parts = [p.strip() for p in line.split(" -> ", 2)]
    if len(parts) < 2:
        raise ValueError("expected 'wrong -> correct -> rule'")
    wrong, correct = parts[0].strip('"“”'), parts[1]
    rule = parts[2] if len(parts) == 3 else None
    return MistakeIn(wrong=wrong, correct=correct, rule=rule)


def _reason(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        err = exc.errors()[0]
        return f"{'.'.join(map(str, err['loc']))}: {err['msg']}"
    return str(exc)


def infer_pos(w: WordIn) -> str | None:
    """A type for a word saved without one, so the vocab book can group it:
    a noun has an article; a verb is translated "to ..." (also "can / to be able to")."""
    if w.article:
        return "noun"
    if any(part.strip().lower().startswith("to ") for part in w.translation.split("/")):
        return "phrase" if " " in w.lemma else "verb"
    return None


def apply_import(session: Session, user_id: int, data: ImportIn) -> ImportResult:
    """Upsert into one user's words and mistakes, in one transaction.
    Re-importing the same words is a no-op for their schedule; re-importing a
    mistake counts it as made again and makes it due now, unless the import is a
    backfill. ``due_at`` on an item sets the first review of a new item only."""
    result = ImportResult()
    lang = data.language_code
    now = datetime.now(UTC)

    for w in _dedupe(data.words, key=lambda w: (w.article, w.lemma)):
        guess = infer_pos(w) if w.pos is None else None
        existing = session.scalar(
            select(Word).where(
                Word.user_id == user_id,
                Word.language_code == lang,
                Word.lemma == w.lemma,
                Word.article.is_(None) if w.article is None else Word.article == w.article,
            )
        )
        if existing is None:
            fields = w.model_dump(exclude_none=True)
            if guess:
                fields["pos"] = guess
            session.add(Word(user_id=user_id, language_code=lang, **fields))
            result.words_created += 1
        else:
            # Fill in or correct details, keep the review schedule.
            for field, value in w.model_dump(exclude_none=True, exclude={"due_at"}).items():
                setattr(existing, field, value)
            if existing.pos is None and guess:
                existing.pos = guess  # a guess never replaces a type that was given
            result.words_updated += 1

    chapter_ids: dict[str, int | None] = {}

    def chapter_id(m: MistakeIn) -> int | None:
        """The linked chapter, or None. An unknown slug is a warning, not a failure:
        it must never roll back the words and mistakes saved with it."""
        if not m.chapter:
            return None
        if m.chapter not in chapter_ids:
            chapter_ids[m.chapter] = session.scalar(
                select(GrammarChapter.id).where(GrammarChapter.slug == m.chapter)
            )
        found = chapter_ids[m.chapter]
        if found is None:
            result.warnings.append(
                f"Unknown grammar chapter {m.chapter!r}: saved the mistake without a link "
                f"({m.correct!r}). Save the chapter first, or check the slug."
            )
        return found

    for m in _dedupe(data.mistakes, key=lambda m: (m.wrong, m.correct)):
        linked = chapter_id(m)
        existing = session.scalar(
            select(Mistake).where(
                Mistake.user_id == user_id,
                Mistake.language_code == lang,
                Mistake.wrong == m.wrong,
                Mistake.correct == m.correct,
            )
        )
        if existing is None:
            fields = m.model_dump(exclude_none=True, exclude={"chapter"})
            session.add(Mistake(user_id=user_id, language_code=lang, chapter_id=linked, **fields))
            result.mistakes_created += 1
        elif data.backfill:
            if linked:
                existing.chapter_id = linked
            result.mistakes_unchanged += 1
        else:
            existing.times_seen += 1
            existing.due_at = now
            if m.rule:
                existing.rule = m.rule
            if linked:
                existing.chapter_id = linked
            result.mistakes_seen_again += 1

    session.commit()
    return result


def _dedupe(items, key):
    """Keep the last occurrence of each key, so a paste with duplicates
    doesn't hit the unique constraint inside one transaction."""
    return list({key(i): i for i in items}.values())
