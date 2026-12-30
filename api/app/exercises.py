"""Turn due items into a varied exercise session, and answers into SM-2 grades.

Pure functions: no database, no clock. The caller passes the items, a pool of
other words to draw wrong options from, and a ``random.Random`` (seeded in
tests). Recognition exercises come first for a new item, production
(typing, sentence building) once it has been answered correctly a few times,
which is the order the material is actually learned in.
"""

import random
import re
from collections.abc import Mapping, Sequence

from app.models import Drill, Mistake, Word
from app.schemas import GAP, ChapterRef, DrillIn, Exercise, ItemRef, Outcome, Pair

OPTION_COUNT = 4
MATCH_SIZE = 5
ARTICLES = ("der", "die", "das")


def german(w: Word) -> str:
    return f"{w.article} {w.lemma}" if w.article else w.lemma


def accepted_german(w: Word) -> list[str]:
    """Typed answers that count as right. "ein / eine" accepts either part."""
    forms = [german(w)]
    if " / " in w.lemma:
        forms += [(f"{w.article} {p}" if w.article else p).strip() for p in w.lemma.split(" / ")]
    return forms


def _forms(text: str) -> list[str]:
    """The alternative meanings in a translation, without parenthetical notes:
    "to drive / to go (by vehicle)" -> ["to drive", "to go"]."""
    plain = re.sub(r"\([^)]*\)", "", text.lower())
    return [f.strip() for f in re.split(r"[/;,]", plain) if f.strip()]


def clashes(a: str, b: str) -> bool:
    """True if two options could both be right: equal once notes are dropped,
    or one contains the other as whole words ("yes" / "yes (contradicting ...)",
    "to play" / "to play guitar"). Such pairs make an unfair multiple choice."""
    for x in _forms(a):
        for y in _forms(b):
            if (
                x == y
                or re.search(rf"\b{re.escape(x)}\b", y)
                or re.search(rf"\b{re.escape(y)}\b", x)
            ):
                return True
    return False


# Spelled differently, pronounced the same. Capitals never sound ("Sie" / "sie").
HOMOPHONES = {"mann": "man", "dass": "das", "seid": "seit", "isst": "ist", "wahr": "war",
              "mehr": "meer", "viel": "fiel", "wider": "wieder", "statt": "stadt"}  # fmt: skip


def sound(w: Word) -> str:
    """Equal for two words that nobody can tell apart by ear. The article is
    spoken too, so "der Mann" and "man" stay different."""
    return " ".join(HOMOPHONES.get(p, p) for p in german(w).lower().split())


def _distractors(
    rng: random.Random, pool: Sequence[Word], word: Word, key, count: int = OPTION_COUNT - 1
) -> list[str]:
    """Wrong options for ``word``, preferring the same part of speech."""
    correct = key(word)
    seen = {correct}
    same, other = [], []
    for w in pool:
        value = key(w)
        if w.id == word.id or value in seen or clashes(value, correct):
            continue
        seen.add(value)
        (same if w.pos and w.pos == word.pos else other).append(value)
    rng.shuffle(same)
    rng.shuffle(other)
    return (same + other)[:count]


def _options(rng, pool, word, key) -> list[str] | None:
    wrong = _distractors(rng, pool, word, key)
    if len(wrong) < 2:
        return None  # too small a vocabulary for a fair multiple choice
    options = [key(word), *wrong]
    rng.shuffle(options)
    return options


def _blank(sentence: str, cloze: str) -> str:
    return re.sub(rf"(?<!\w){re.escape(cloze)}(?!\w)", "_____", sentence, count=1)


def _ref(w: Word) -> ItemRef:
    return ItemRef(kind="word", id=w.id)


W_WORDS = {"wer", "was", "wo", "wann", "warum", "wie", "woher", "wohin", "welche", "welcher",
           "welches", "welchen", "wen", "wem", "wieso", "weshalb"}  # fmt: skip
ENDINGS = ".?!"


def is_one_sentence(text: str) -> bool:
    """Good for putting in order: one sentence of 3-12 words, not a list or a
    pair of sentences ("ich bin, du bist, ..." or "Hallo! Ich heiße Anna.")."""
    body = text.strip().rstrip(ENDINGS)
    words = body.split()
    return 3 <= len(words) <= 12 and not any(c in body for c in ".?!;/–—:") and body.count(",") <= 1


def split_ending(sentence: str) -> tuple[str, str]:
    """The sentence without its final punctuation, and that punctuation. A
    sentence saved without one gets "?" if it opens with a W-word, else "."."""
    s = sentence.strip()
    if s and s[-1] in ENDINGS:
        return s[:-1].rstrip(), s[-1]
    first = s.split()[0].lower() if s else ""
    return s, "?" if first in W_WORDS else "."


def _tiles(sentence: str, rng: random.Random) -> list[str]:
    tiles = sentence.split()
    shuffled = tiles[:]
    for _ in range(5):  # a shuffle that equals the answer would be no exercise
        rng.shuffle(shuffled)
        if shuffled != tiles:
            break
    return shuffled


def word_exercise(w: Word, pool: Sequence[Word], rng: random.Random) -> Exercise:
    """One exercise for one word, harder as ``w.repetitions`` grows."""
    ref = [_ref(w)]
    de = german(w)
    reps = w.repetitions
    has_sentence = bool(w.example and w.cloze)
    sentence_tiles = bool(w.example and is_one_sentence(w.example))
    is_noun = w.article in ARTICLES

    def choose_de_en() -> Exercise | None:
        opts = _options(rng, pool, w, lambda x: x.translation)
        return opts and Exercise(
            type="choose_de_en", items=ref, production=False, prompt=de, audio=de,
            options=opts, answer=w.translation,
        )  # fmt: skip

    def choose_en_de() -> Exercise | None:
        opts = _options(rng, pool, w, german)
        return opts and Exercise(
            type="choose_en_de", items=ref, production=False, prompt=w.translation,
            options=opts, answer=de,
        )  # fmt: skip

    def listen_choose() -> Exercise | None:
        # "Sie" and "sie" sound the same, so only one of them can be an option.
        distinct = [p for p in pool if sound(p) != sound(w)]
        opts = _options(rng, distinct, w, lambda x: x.translation)
        return opts and Exercise(
            type="listen_choose", items=ref, production=False, prompt="What do you hear?",
            audio=de, options=opts, answer=w.translation,
        )  # fmt: skip

    def listen_type() -> Exercise:
        return Exercise(
            type="listen_type", items=ref, production=True, prompt="Type what you hear",
            audio=de, answer=de, accept=accepted_german(w), hint=w.translation,
        )  # fmt: skip

    def pick_article() -> Exercise:
        return Exercise(
            type="pick_article", items=ref, production=False, prompt=w.lemma,
            options=list(ARTICLES), answer=w.article or "", hint=w.translation, audio=de,
        )  # fmt: skip

    def fill_choose() -> Exercise | None:
        assert w.example and w.cloze
        opts = _options(rng, [p for p in pool if p.cloze], w, lambda x: x.cloze or "")
        return opts and Exercise(
            type="fill_choose", items=ref, production=False,
            prompt=_blank(w.example, w.cloze), options=opts, answer=w.cloze,
            hint=w.example_translation, audio=w.example,
        )  # fmt: skip

    def fill_type() -> Exercise:
        assert w.example and w.cloze
        return Exercise(
            type="fill_type", items=ref, production=True, prompt=_blank(w.example, w.cloze),
            answer=w.cloze, hint=w.example_translation, audio=w.example,
        )  # fmt: skip

    def type_german() -> Exercise:
        return Exercise(
            type="type_german", items=ref, production=True, prompt=w.translation,
            answer=de, accept=accepted_german(w), audio=de,
        )  # fmt: skip

    def reorder() -> Exercise:
        assert w.example
        body, ending = split_ending(w.example)
        return Exercise(
            type="reorder", items=ref, production=True,
            prompt=w.example_translation or w.translation,
            tiles=_tiles(body, rng), ending=ending, answer=body + ending, audio=w.example,
        )  # fmt: skip

    # Candidates by how well the item is known. Each may return None when it
    # can't be built (no example sentence, vocabulary too small).
    if reps == 0:
        tier = [choose_de_en, listen_choose, choose_en_de]
        if is_noun:
            tier.append(pick_article)
    elif reps <= 2:
        tier = [choose_en_de, listen_choose, listen_type]
        if has_sentence:
            tier += [fill_choose, fill_type]
        if sentence_tiles:
            tier.append(reorder)
        if is_noun:
            tier.append(pick_article)
    else:
        tier = [type_german, listen_type]
        if has_sentence:
            tier.append(fill_type)
        if sentence_tiles:
            tier.append(reorder)

    rng.shuffle(tier)
    for build in tier:
        exercise = build()
        if exercise is not None:
            return exercise
    return type_german()  # always possible


def mistake_exercise(
    m: Mistake,
    pool: Sequence[Mistake],
    rng: random.Random,
    chapter: ChapterRef | None = None,
) -> Exercise:
    ref = [ItemRef(kind="mistake", id=m.id)]
    if m.repetitions == 0 or m.wrong == m.correct:
        options = [m.wrong, m.correct]
        rng.shuffle(options)
        return Exercise(
            type="fix_choose", items=ref, production=False, prompt="Which sentence is correct?",
            options=options, answer=m.correct, explanation=m.rule, chapter=chapter,
        )  # fmt: skip
    return Exercise(
        type="fix_type", items=ref, production=True, prompt=m.wrong, answer=m.correct,
        hint="Fix the mistake", explanation=m.rule, chapter=chapter,
    )  # fmt: skip


def drill_exercise(d: Drill, rng: random.Random, chapter: ChapterRef | None = None) -> Exercise:
    c = DrillIn.model_validate(d.content)
    options = list(c.options)
    rng.shuffle(options)
    tiles, ending = [], None
    answer = sentence = c.answer
    if c.type == "reorder":
        body, ending = split_ending(c.answer)
        tiles, answer = _tiles(body, rng), body + ending
    elif c.type.startswith("fill_"):
        # Read the whole sentence aloud, without the "(fahren)" cue after the gap.
        sentence = re.sub(rf"{GAP}(\s*\([^)]*\))?", lambda _: c.answer, c.prompt)
    return Exercise(
        type=c.type, items=[ItemRef(kind="drill", id=d.id)], production=c.type != "fill_choose",
        prompt=c.prompt.replace(GAP, "_____"), audio=sentence, options=options, answer=answer,
        accept=c.accept, tiles=tiles, ending=ending, hint=c.translation,
        explanation=c.explanation, chapter=chapter,
    )  # fmt: skip


def match_exercise(words: Sequence[Word]) -> Exercise:
    return Exercise(
        type="match_pairs", items=[_ref(w) for w in words], production=False,
        prompt="Match the pairs",
        pairs=[Pair(item=_ref(w), left=german(w), right=w.translation) for w in words],
    )  # fmt: skip


def build_session(
    words: Sequence[Word],
    mistakes: Sequence[Mistake],
    word_pool: Sequence[Word],
    rng: random.Random,
    chapters: Mapping[int, tuple[str, str]] | None = None,
) -> list[Exercise]:
    """Exercises for ``words`` and ``mistakes``, mixed. Five new-ish words become
    one matching round; every other item gets its own exercise."""
    words = list(words)
    exercises: list[Exercise] = []

    easy = [w for w in words if w.repetitions <= 1]
    if len(easy) >= MATCH_SIZE:
        group = easy[:MATCH_SIZE]
        words = [w for w in words if w not in group]
        exercises.append(match_exercise(group))

    exercises += [word_exercise(w, word_pool, rng) for w in words]
    chapters = chapters or {}

    def ref(m: Mistake) -> ChapterRef | None:
        found = chapters.get(m.chapter_id) if m.chapter_id else None
        return ChapterRef(slug=found[0], title=found[1]) if found else None

    exercises += [mistake_exercise(m, mistakes, rng, ref(m)) for m in mistakes]
    rng.shuffle(exercises)
    return exercises


# --- Answers to grades ----------------------------------------------------------


def grade_for(outcome: Outcome, production: bool) -> int:
    """SM-2 grade (0-5) for the first attempt at an item.

    Wrong fails the item (it comes back tomorrow). A typo that was still
    understood is "hard". A right answer is "good" when the item was only
    recognised and "easy" when it was produced from memory.
    """
    if outcome == "wrong":
        return 1
    if outcome == "near":
        return 3
    return 5 if production else 4
