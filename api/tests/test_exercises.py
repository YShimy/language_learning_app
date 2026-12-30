import random
from types import SimpleNamespace

import pytest

from app import exercises
from app.exercises import build_session, grade_for, mistake_exercise, word_exercise


def word(
    i, lemma, translation, *, article=None, pos="noun", reps=0, example=None, cloze=None, tr=None
):
    return SimpleNamespace(
        id=i, article=article, lemma=lemma, translation=translation, pos=pos, plural=None,
        repetitions=reps, example=example, cloze=cloze, example_translation=tr,
    )  # fmt: skip


POOL = [
    word(1, "Vater", "father", article="der", example="Das ist mein Vater.", cloze="Vater", tr="That is my father."),
    word(2, "Mutter", "mother", article="die", example="Meine Mutter kocht.", cloze="Mutter", tr="My mother cooks."),
    word(3, "Hund", "dog", article="der"),
    word(4, "Katze", "cat", article="die"),
    word(5, "fahren", "to drive", pos="verb", example="Er fährt nach Berlin.", cloze="fährt", tr="He drives to Berlin."),
    word(6, "gehen", "to go", pos="verb"),
]  # fmt: skip


def rng(seed=1):
    return random.Random(seed)


@pytest.mark.parametrize("seed", range(30))
def test_every_exercise_is_well_formed(seed):
    for reps in (0, 1, 3):
        for w in POOL:
            w.repetitions = reps
            ex = word_exercise(w, POOL, rng(seed))
            assert ex.items[0].id == w.id
            if ex.options:
                assert ex.answer in ex.options, ex.type
                assert len(set(ex.options)) == len(ex.options), ex.type
            if ex.type in ("fill_choose", "fill_type"):
                assert "_____" in ex.prompt
                assert w.cloze not in ex.prompt.split()
            if ex.type == "reorder":
                assert ex.ending and ex.answer.endswith(ex.ending)
                body = ex.answer[: -len(ex.ending)].split()
                assert sorted(ex.tiles) == sorted(body)
                assert ex.tiles != body
            if ex.type in ("type_german", "listen_type"):
                assert ex.answer in ex.accept
                assert ex.production
            if ex.type == "pick_article":
                assert ex.answer == w.article
    for w in POOL:
        w.repetitions = 0


def test_new_words_get_recognition_and_known_words_get_production():
    for seed in range(40):
        new = word_exercise(POOL[0], POOL, rng(seed))
        assert not new.production, new.type
        known = word_exercise(
            SimpleNamespace(**{**vars(POOL[0]), "repetitions": 4}), POOL, rng(seed)
        )
        assert known.production, known.type


def test_pick_article_only_for_nouns_with_an_article():
    seen = set()
    for seed in range(60):
        seen.add(word_exercise(POOL[4], POOL, rng(seed)).type)  # fahren
    assert "pick_article" not in seen


def test_tiny_vocabulary_falls_back_to_typing_instead_of_a_broken_multiple_choice():
    verb = SimpleNamespace(**{**vars(POOL[4]), "example": None, "cloze": None})
    for seed in range(20):
        assert word_exercise(verb, POOL[:1], rng(seed)).type == "type_german"


def test_ein_eine_accepts_either_form():
    w = word(9, "ein / eine", "a / an", pos="other")
    assert set(exercises.accepted_german(w)) == {"ein / eine", "ein", "eine"}


def test_five_new_words_become_one_matching_round():
    words = [word(i, f"w{i}", f"t{i}") for i in range(10, 17)]
    session = build_session(words, [], words + POOL, rng())
    matches = [e for e in session if e.type == "match_pairs"]
    assert len(matches) == 1 and len(matches[0].pairs) == 5
    graded = {(i.kind, i.id) for e in session for i in e.items}
    assert graded == {("word", w.id) for w in words}  # nothing dropped or doubled
    assert sum(len(e.items) for e in session) == 7


def test_mistake_exercises():
    m = SimpleNamespace(
        id=1,
        wrong="Ich habe ein Bruder.",
        correct="Ich habe einen Bruder.",
        rule="r",
        repetitions=0,
    )
    first = mistake_exercise(m, [m], rng())
    assert first.type == "fix_choose" and set(first.options) == {m.wrong, m.correct}
    m.repetitions = 2
    again = mistake_exercise(m, [m], rng())
    assert again.type == "fix_type" and again.answer == m.correct and again.explanation == "r"


def test_grade_mapping():
    assert grade_for("wrong", False) == grade_for("wrong", True) == 1
    assert grade_for("near", True) == 3
    assert grade_for("correct", False) == 4
    assert grade_for("correct", True) == 5


def test_clashing_options_are_not_offered_together():
    assert exercises.clashes("yes", "yes (contradicting a negative question)")
    assert exercises.clashes("to go (on foot)", "to drive / to go (by vehicle)")
    assert exercises.clashes("to play", "to play guitar")
    assert not exercises.clashes("it", "I")
    assert not exercises.clashes("who", "where")
    pool = [
        word(1, "ja", "yes", pos="other"),
        word(2, "doch", "yes (contradicting a negative question)", pos="other"),
        *[word(10 + i, f"w{i}", f"thing{i}", pos="other") for i in range(5)],
    ]
    for seed in range(30):
        ex = word_exercise(pool[0], pool, rng(seed))
        if ex.options:
            assert "yes (contradicting a negative question)" not in ex.options


def test_words_that_sound_the_same_are_not_offered_together_when_listening():
    formal = word(1, "Sie", "you (formal)", pos="pronoun")
    she = word(2, "sie", "she; they", pos="pronoun")
    pool = [
        formal,
        she,
        *[word(10 + i, f"w{i}", f"thing{i}", pos="pronoun") for i in range(2)],
    ]
    heard = 0
    for seed in range(60):
        for asked, twin in ((formal, she), (she, formal)):
            ex = word_exercise(asked, pool, rng(seed))
            if ex.type == "listen_choose":
                heard += 1
                assert asked.translation in ex.options
                assert twin.translation not in ex.options
    assert heard


def test_sound_ignores_spelling_but_hears_the_article():
    assert exercises.sound(word(1, "Seid", "are")) == exercises.sound(word(2, "seit", "since"))
    man, mann = word(1, "man", "one"), word(2, "Mann", "man", article="der")
    assert exercises.sound(man) != exercises.sound(mann)


@pytest.mark.parametrize(
    "text, ok",
    [
        ("Das ist mein Vater.", True),
        ("Wo wohnst du?", True),
        ("ich bin, du bist, er ist, wir sind, ihr seid, sie sind", False),  # a list
        ("Hallo! Ich heiße Anna.", False),  # two sentences
        ("ein Hund, ein Buch, eine Katze", False),
        ("Ja.", False),  # too short
    ],
)
def test_only_single_sentences_become_word_order(text, ok):
    assert exercises.is_one_sentence(text) is ok


@pytest.mark.parametrize(
    "text, body, ending",
    [
        ("Das ist mein Vater.", "Das ist mein Vater", "."),
        ("Hast du Zeit?", "Hast du Zeit", "?"),
        ("Wo wohnst du", "Wo wohnst du", "?"),  # saved without "?": a W-word opens it
        ("Er fährt nach Berlin", "Er fährt nach Berlin", "."),
    ],
)
def test_ending_is_split_off(text, body, ending):
    assert exercises.split_ending(text) == (body, ending)


def test_reorder_tiles_carry_no_final_punctuation():
    w = word(9, "wohnen", "to live", pos="verb", reps=1, example="Wo wohnst du?", cloze="wohnst")
    for seed in range(40):
        ex = word_exercise(w, POOL, rng(seed))
        if ex.type == "reorder":
            assert ex.ending == "?" and ex.answer == "Wo wohnst du?"
            assert sorted(ex.tiles) == sorted(["Wo", "wohnst", "du"])
            return
    pytest.fail("no reorder exercise in 40 seeds")
