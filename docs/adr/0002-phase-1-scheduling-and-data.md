# ADR 0002: SM-2 scheduling with a review log, one table per item type

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** Youssef

## Context

Phase 1 needs to bring words and mistakes back for review on a schedule. Constraints: one user, about 30 minutes a day, a free Postgres (Neon) with 1 GB of storage, and app code kept small because the project is judged on how it is run, not on features. Two choices had real tension:

1. Which scheduling algorithm.
2. How to store two kinds of reviewable item (words and mistakes) that share scheduling fields but have different content.

## Decision

- Schedule with **SM-2**, as pure functions (`api/app/srs.py`) with no database access.
- Store an append-only **`review_log`** (item, grade, interval before and after, time) for every answer, even though SM-2 itself doesn't need it.
- Use **one table per item type** (`words`, `mistakes`), each carrying the same SM-2 columns through a shared mixin.
- On a failed answer (grade below 3), reset repetitions and keep the ease factor unchanged, as the original 1987 description says.

## Alternatives considered

### FSRS instead of SM-2
FSRS schedules more efficiently, but it needs fitted parameters, and fitting needs review history that doesn't exist yet. SM-2 is a few lines and easy to test by hand. The review log is what makes switching later possible: it is the training data FSRS needs, and it can't be reconstructed after the fact.

### One generic `items` table with a `kind` column and JSON content
This means one query for "what's due", but the content would be untyped JSON, and the database couldn't enforce uniqueness ("this word exists once"). Two small tables keep constraints in the database, at the cost of merging two queries in Python.

### Updating the ease factor on failures too
Many SM-2 implementations do this, which lowers ease faster for hard items. The original text leaves it unchanged. I chose the original and documented it in a test, so a later change is a deliberate decision.

## Consequences

**Good:** the scheduler is unit-tested without a database; switching algorithms is a change to one module plus a backfill from `review_log`; uniqueness is enforced by Postgres (`NULLS NOT DISTINCT` on `(language_code, article, lemma)`).

**Bad:** every new reviewable type (for example grammar exercises) needs its own table and a branch in the due-cards query. `review_log.item_id` can't have a foreign key, because it points into two tables.

**Risks:** SM-2's fixed 1-day and 6-day steps can feel too slow or too fast at A1. The signal: many reviews graded 0 to 2 right after a 6-day interval. The review log will show that.
