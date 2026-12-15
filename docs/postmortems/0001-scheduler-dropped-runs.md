# Incident 0001: GitHub Actions schedules almost never ran, so reminders and keep-alive silently failed

**Date:** found 2026-12-15 (the schedules were added 2026-12-13/14)
**Severity:** Minor (single-user app, no data loss; the daily reminder never arrived and the API kept sleeping)
**Duration:** about 1 day of use before it was noticed; detection to fix is in PR 1
**Detected by:** user report ("the reminder isn't working, and the server disconnects when I leave the app"), then confirmed from the Actions run history

## Summary
The daily push reminder and the Render keep-alive both depended on GitHub Actions `schedule` triggers. In the ~26 hours checked, each workflow had exactly one scheduled run instead of about 24 (reminder, hourly) and about 228 (keep-alive, every 5 min in the waking window). The app code was fine; the scheduler was the weak link. Fix: move both jobs to cron-job.org and give it a key that can call only the reminder endpoint.

## Impact
- No reminder push reached the phone.
- The free Render API went to sleep after 15 idle minutes, so the first request after a break took up to a minute, and the Claude connector's first call could fail (ADR 0001, Q3).
- Nothing alerted anyone: both workflows showed "success" for the runs that did happen.

## Timeline
Times are UTC, 2026-12-15 unless noted.

| Time | Event |
|---|---|
| Dec 14, ~14:37 | Last merge to `main`; the schedules are live. |
| Dec 15 | User reports the reminder doesn't arrive and the app "disconnects" after a while. |
| 15:5x | `gh api .../workflows/reminder.yml/runs` and `.../keepalive.yml/runs` each return **one** run (10:45 and 10:47). The workflows are `active`. |
| 15:5x | The log of the one reminder run shows `{"sent":0,"skipped_studied":0,"not_yet":1,"removed_expired":0,"failed":0}`. One subscription exists and it was before the chosen hour, so the push code works. |

## Symptom
Per-workflow run history, queried from the API:

```
reminder.yml   2026-12-15T10:45:23Z  completed  success  schedule      (only one run)
keepalive.yml  2026-12-15T10:47:00Z  completed  success  schedule      (only one run)
```

Expected: `5 * * * *` hourly, and `*/5 4-22 * * *` every 5 minutes.

## What we thought it was
First suspicion (the plan, before looking at run history): the reminder was not subscribed, or the push code or VAPID setup was broken, and "the server disconnects" was ordinary free-tier sleeping. That was reasonable: push on iPhone only works from a Home Screen app on iOS 16.4+, and the code path had only been tested with a fake sender. What ruled it out: the one reminder run that did happen reached the API, authenticated, and found a subscription (`not_yet: 1`). So subscription, key and endpoint all worked; the missing piece was runs.

## Root cause
Contributing factors; no single one is the cause.

- **Scheduled workflows are best-effort.** GitHub documents that `schedule` events can be delayed and, under load, dropped. A five-minute or hourly cadence on the free tier is far beyond what it promises. (Why this repo got only one run each is inferred from the history; I did not see GitHub's internal queue.)
- **Both jobs are on the hot path of a feature, so one missed run is a missed feature.** The reminder relies on an hourly hit, and the keep-alive's whole point is never missing a 15-minute gap.
- **No dead-man's switch.** A workflow that never runs produces no failure, so nothing alerted.
- **The "success" checks measured the wrong thing.** CI and the feature docs said the reminder was verified, but only the code and one manual run were checked, not that it fires on schedule.

The cheapest intervention point: run the schedule somewhere built for it.

## Resolution (PR 1)
- Schedules moved to cron-job.org: `GET /healthz` every 10 min (04:00-22:59 UTC) and `POST /api/push/send-reminders` every 15 min.
- New `CRON_API_KEY` that the auth middleware accepts only for `POST /api/push/send-reminders` (`api/app/auth.py`, test `test_cron_key_only_works_for_send_reminders`), so a leak at the third party can't read or change data.
- The GitHub workflows stay as `workflow_dispatch` fallbacks.

## Detection gap
It ran unnoticed until the user saw the symptom. The app has no alert for "no reminder job has called in for N hours".

## Action items
| Action | Type | Status |
|---|---|---|
| Move keep-alive and reminder triggers to cron-job.org | Prevent | In PR 1; the user must create the two jobs and set `CRON_API_KEY` on Render |
| Scope the scheduler's key to the one endpoint it needs | Mitigate | Done in PR 1 |
| Enable cron-job.org "notify on failure" for both jobs | Detect | Pending (manual) |
| Record each `send-reminders` call and surface "last reminder run" on the Settings screen, so a silent scheduler is visible | Detect | Planned (PR 4) |
| Confirm a real push reaches the phone after the next deploy | Verify | Pending (needs the user's phone) |

## Lessons
- Class of failure: **silent non-execution**. A scheduled job that doesn't run reports nothing. Detect it by watching for the *expected effect* (a recent call, a delivered push), not by watching for errors.
- "Verified" must say what was verified. A code path tested with a fake sender and one manual run does not show that the schedule fires.
- Give third-party triggers the smallest key that does their one job.
