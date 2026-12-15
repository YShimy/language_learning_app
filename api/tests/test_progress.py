from datetime import date, timedelta

from app.progress import compute_streak

D0 = date(2026, 12, 1)


def days(*offsets):
    return {D0 + timedelta(days=o) for o in offsets}


def test_no_history():
    s = compute_streak(set(), D0)
    assert (s.current, s.best, s.freezes) == (0, 0, 0)


def test_consecutive_days_count_and_today_is_open():
    # Met Dec 1-3; today is Dec 4 and not met yet: streak is still 3.
    s = compute_streak(days(0, 1, 2), D0 + timedelta(days=3))
    assert (s.current, s.met_today) == (3, False)
    # Meeting today makes it 4.
    s = compute_streak(days(0, 1, 2, 3), D0 + timedelta(days=3))
    assert (s.current, s.met_today) == (4, True)


def test_a_missed_day_breaks_the_streak_without_a_freeze():
    s = compute_streak(days(0, 1, 2, 4), D0 + timedelta(days=4))  # day 3 missed
    assert (s.current, s.best) == (1, 3)


def test_freeze_is_earned_on_the_seventh_day_and_saves_the_next_miss():
    week = list(range(7))  # 7 days -> 1 freeze banked
    s = compute_streak(days(*week), D0 + timedelta(days=7))
    assert (s.current, s.freezes) == (7, 1)
    # Day 7 is missed, day 8 met: the freeze is used on day 7 and the streak lives.
    s = compute_streak(days(*week, 8), D0 + timedelta(days=8))
    assert s.current == 8 and s.freezes == 0
    assert s.frozen_days == {D0 + timedelta(days=7)}


def test_freeze_does_not_cover_two_misses_in_a_row_with_only_one_banked():
    week = list(range(7))
    s = compute_streak(days(*week, 9), D0 + timedelta(days=9))  # days 7 and 8 missed
    assert s.current == 1
    assert s.freezes == 0


def test_freezes_are_capped_at_two():
    s = compute_streak(days(*range(28)), D0 + timedelta(days=28))
    assert (s.current, s.freezes) == (28, 2)


def test_a_freeze_is_not_used_for_the_open_day():
    week = list(range(7))
    s = compute_streak(days(*week), D0 + timedelta(days=7))
    assert s.freezes == 1 and not s.frozen_days  # today (day 7) not met, nothing spent


def test_best_streak_survives_a_break():
    s = compute_streak(days(0, 1, 2, 3, 4, 10, 11), D0 + timedelta(days=11))
    assert (s.current, s.best) == (2, 5)
