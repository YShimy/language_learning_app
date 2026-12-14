from datetime import UTC, datetime

import pytest

from app.srs import MIN_EASE, SrsState, next_due, review


def test_first_two_intervals_are_1_then_6_days():
    s = review(SrsState(), 4)
    assert (s.interval_days, s.repetitions) == (1, 1)
    s = review(s, 4)
    assert (s.interval_days, s.repetitions) == (6, 2)


def test_third_interval_multiplies_by_ease():
    s = SrsState(ease=2.5, interval_days=6, repetitions=2)
    assert review(s, 4).interval_days == 15  # round(6 * 2.5)


@pytest.mark.parametrize(("grade", "delta"), [(5, 0.1), (4, 0.0), (3, -0.14)])
def test_ease_changes_with_grade(grade, delta):
    assert review(SrsState(ease=2.5), grade).ease == pytest.approx(2.5 + delta)


def test_failure_resets_repetitions_and_keeps_ease():
    s = SrsState(ease=2.2, interval_days=40, repetitions=5)
    after = review(s, 2)
    assert after == SrsState(ease=2.2, interval_days=1, repetitions=0)


def test_ease_never_drops_below_minimum():
    s = SrsState(ease=MIN_EASE)
    for _ in range(5):
        s = review(s, 3)
    assert s.ease == MIN_EASE


@pytest.mark.parametrize("grade", [-1, 6])
def test_rejects_out_of_range_grades(grade):
    with pytest.raises(ValueError):
        review(SrsState(), grade)


def test_next_due_adds_interval_days():
    now = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
    assert next_due(now, SrsState(interval_days=6)).day == 20
