"""SM-2 spaced repetition, as published by Piotr Wozniak (SuperMemo, 1987).

Pure functions, no database: easy to unit-test and to swap for FSRS later.
https://super-memory.com/english/ol/sm2.htm
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

MIN_EASE = 1.3
PASSING_GRADE = 3


@dataclass(frozen=True)
class SrsState:
    ease: float = 2.5
    interval_days: int = 0
    repetitions: int = 0


def review(state: SrsState, grade: int) -> SrsState:
    """Return the new state after answering with ``grade`` (0 = blackout, 5 = perfect)."""
    if not 0 <= grade <= 5:
        raise ValueError(f"grade must be 0..5, got {grade}")

    if grade < PASSING_GRADE:
        # Failed: start the item's repetitions again, tomorrow. The original
        # algorithm leaves the ease factor unchanged on a failure.
        return SrsState(ease=state.ease, interval_days=1, repetitions=0)

    if state.repetitions == 0:
        interval = 1
    elif state.repetitions == 1:
        interval = 6
    else:
        interval = round(state.interval_days * state.ease)

    q = 5 - grade
    ease = max(MIN_EASE, state.ease + (0.1 - q * (0.08 + q * 0.02)))
    return SrsState(ease=round(ease, 4), interval_days=interval, repetitions=state.repetitions + 1)


def next_due(now: datetime, state: SrsState) -> datetime:
    return now + timedelta(days=state.interval_days)
