from app.importer import parse_mistake, parse_text, parse_word

REPORT = """CHECKPOINT 2 RESULTS (Lessons 10–20)
Score: 17/21

FEHLER (my version -> correct -> rule):
- "Ich habe [ein] Bruder." -> einen -> Masculine accusative: ein → einen.
- this line has no arrow

MY SENTENCES (please correct):
1. Ich fahre nach Berlin -> should be ignored, not a mistake

WORTSCHATZ
der Vater, die Väter = father | Mein Vater ist Lehrer.
fahren = to drive
Bruder
"""


def test_parse_word_with_article_plural_and_example():
    w = parse_word("der Vater, die Väter = father | Mein Vater ist Lehrer.")
    assert (w.article, w.lemma, w.plural, w.translation, w.example) == (
        "der",
        "Vater",
        "Väter",
        "father",
        "Mein Vater ist Lehrer.",
    )


def test_parse_word_without_article():
    w = parse_word("fahren = to drive")
    assert (w.article, w.lemma, w.plural, w.example) == (None, "fahren", None, None)


def test_parse_mistake_keeps_unicode_arrows_in_rule():
    m = parse_mistake('"Ich habe [ein] Bruder." -> einen -> ein → einen.')
    assert m.wrong == "Ich habe [ein] Bruder."
    assert m.correct == "einen"
    assert m.rule == "ein → einen."


def test_parse_text_reads_sections_and_reports_bad_lines():
    words, mistakes, skipped = parse_text(REPORT)
    assert [w.lemma for w in words] == ["Vater", "fahren"]
    assert len(mistakes) == 1
    assert {s.line for s in skipped} == {"this line has no arrow", "Bruder"}


# --- exercise fields ----------------------------------------------------------

import json  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.schemas import WordIn  # noqa: E402

DATA = Path(__file__).resolve().parents[2] / "data"


def test_cloze_must_be_a_whole_word_in_the_example():
    base = {"lemma": "fahren", "translation": "to drive"}
    sentence = "Er fährt nach Berlin."
    assert WordIn(**base, example=sentence, cloze="fährt").cloze == "fährt"
    with pytest.raises(ValidationError, match="not a whole word"):
        WordIn(**base, example=sentence, cloze="fahr")
    with pytest.raises(ValidationError, match="needs an example"):
        WordIn(**base, cloze="fährt")


def test_pos_is_restricted():
    with pytest.raises(ValidationError):
        WordIn(lemma="x", translation="y", pos="verbish")


def test_examples_file_matches_the_backfill_words_and_validates():
    base = json.loads((DATA / "backfill-lessons-01-23.json").read_text())["words"]
    extra = json.loads((DATA / "examples-v2.json").read_text())["words"]
    key = lambda w: (w.get("article"), w["lemma"])  # noqa: E731
    assert [key(w) for w in base] == [key(w) for w in extra]
    parsed = [WordIn(**w) for w in extra]  # raises if any cloze is not in its sentence
    assert all(w.pos and w.example and w.example_translation for w in parsed)


def test_word_type_is_guessed_when_missing_and_never_overwrites(client):
    from app.models import Word  # noqa: F401

    body = {"words": [
        {"lemma": "können", "translation": "can / to be able to"},
        {"lemma": "spielen", "translation": "to play"},
        {"article": "der", "lemma": "Tisch", "translation": "table"},
        {"lemma": "Gitarre spielen", "translation": "to play guitar"},
        {"lemma": "schnell", "translation": "fast"},
        {"lemma": "gern", "translation": "gladly", "pos": "adv"},
    ]}  # fmt: skip
    assert client.post("/api/import", json=body).status_code == 200
    types = {w["lemma"]: w["pos"] for w in client.get("/api/words").json()}
    assert types == {
        "können": "verb", "spielen": "verb", "Tisch": "noun",
        "Gitarre spielen": "phrase", "schnell": None, "gern": "adv",
    }  # fmt: skip
    # Re-saving without a type keeps the type that was given.
    client.post("/api/import", json={"words": [{"lemma": "gern", "translation": "gladly"}]})
    assert {w["lemma"]: w["pos"] for w in client.get("/api/words").json()}["gern"] == "adv"


def test_word_type_migration_covers_the_vocabulary():
    import importlib.util
    import os

    here = os.path.dirname(__file__)
    path = os.path.join(here, "..", "migrations", "versions", "0009_word_types.py")
    spec = importlib.util.spec_from_file_location("word_types", path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    allowed = {"noun", "verb", "adj", "adv", "pron", "num", "phrase", "other"}
    assert len(m.TYPES) == 184 and all(pos in allowed for _, _, pos in m.TYPES)
    verbs = {lemma for _, lemma, pos in m.TYPES if pos == "verb"}
    assert {"können", "möchten", "müssen"} <= verbs
