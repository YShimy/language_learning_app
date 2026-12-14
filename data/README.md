# Backfill data

`backfill-lessons-01-23.json` holds the vocabulary of Lessons 1–23 (from the
course reference PDFs and the Unit 3 notes) and the mistakes recorded in the
Lesson 22–23 quizzes. It was imported once on 2026-12-14, when the app started
logging, so the history from before the app exists in it.

It is a `POST /api/import` body with `"backfill": true`, so running it again
changes nothing: existing words keep their schedule and existing mistakes are
not counted twice. Words are interleaved across lessons. When importing, set
`due_at` on each item to spread the first reviews out (the 2026-12-14 run
introduced the 10 mistakes and 10 words on day 0, then 15 words a day), so
the backlog doesn't land as hundreds of reviews on one day.
