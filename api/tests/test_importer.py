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
