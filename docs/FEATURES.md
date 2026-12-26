# Deutsch app: features and next steps

Deutsch is a German course with accounts: everyone shares the lessons, and each user has their own words, mistakes, streak and reviews, which come back at the right time. It runs for free on Render and Neon, and the owner's Claude project writes into it directly through an MCP connector.

| What | Where |
|---|---|
| App (add it to the iPhone Home Screen) | <https://deutsch-web-ekcx.onrender.com> |
| API and Claude connector | `https://deutsch-api-gcpv.onrender.com` (connector at `/mcp`) |
| Keys | Render, deutsch-api, Environment: `API_KEY` (sets the owner's login, at `#/setup` in the app) and `CONNECTOR_API_KEY` (Claude) |

## Features

Each feature is covered by automated tests; all but grammar and conversation practice were checked on the live app on 2026-12-14, except push delivery to a real phone.

| Feature | What it does | Where |
|---|---|---|
| Accounts | Sign up with a username and password, "remember me" (90 days, or 12 hours without it), change password, delete account. New users start at lesson 1 with every lesson open. | App, login screen and Settings |
| People (admin) | Who uses the app, when they were last here and their streak; give someone a new password; delete an account; close sign-up. | App, Settings → People and sign-up |
| Practice | A mixed session of exercises for what is due: multiple choice, listening, der/die/das, fill the gap, typing, sentence building, matching, and fixing your own mistakes. The app checks answers (typos and missing umlauts pass but are shown; wrong articles fail) and turns the first attempt into the SM-2 grade. Wrong answers repeat once at the end. "Keep going" practises your shakiest items. | App, Üben tab |
| Grammar practice | 22 A1 grammar topics with 12 exercises each: gaps, sentence order, fixing mistakes, translation. Practise one topic or a mixed round across all of them; the app shows which topics are solid. Endings are judged strictly. | App, Grammatik tab |
| Conversation missions | A spoken role-play per lesson, done with an AI app in voice mode. The owner's Claude saves the mistakes into the reviews by itself; others paste them into Import. | App, Sprechen tab |
| Say it aloud | An English prompt and a countdown: say the German, hear it, grade yourself. Optional; never in the daily session. | App, Sprechen tab |
| Listening | 12 two-person dialogues with questions first and the transcript after. Optional; never in the daily session. | App, Sprechen tab |
| Import | Paste a lesson report. Lines under `WORTSCHATZ` (`der Vater, die Väter = father \| example`) become words; lines under `FEHLER` (`wrong -> correct -> rule`) become mistakes. Re-importing never duplicates a word; a repeated mistake counts as made again and comes back right away. Unreadable lines are listed with the reason. | App, Import tab |
| Vocab book | Every word grouped by lesson, type, article or strength; search; Starred and Difficult filters; 🔊, plural, example with translation, how well you know each word; practise one lesson. | App, Wörter tab |
| Listen | 🔊 reads the German aloud with the device's built-in speech. (Speaking practice was removed: it didn't work on iPhone.) | Practice exercises |
| Goal and streak | A daily goal you can change (5 to 100 answers), a streak, one automatic freeze earned every 7 days (max 2), and the last seven days on the home screen. | App, Üben tab |
| Daily reminder | A push a day at a chosen hour while the goal is unmet, plus a "streak at risk" push at a second chosen hour (default 21:00). Skipped once the goal is met. On iPhone it works only once the app is on the Home Screen. | App, Settings |
| Claude connector | Claude can get today's plan (due items and frequent mistakes), list due reviews, save a session's words and mistakes in one call, search vocabulary and check progress. The log stores no course level. | Claude, connector tools |

Without a login the API answers 401. Nobody sees another user's words, mistakes or answers.

## How it runs

It costs nothing. Every merge to `main` deploys automatically, and CI tests every pull request first.

- **Hosting:** the API (one Docker container: REST API and connector) runs on Render's free plan in Oregon. The web app is a Render static site. The database is Neon's free Postgres, also in Oregon.
- **Keep-alive:** Render's free plan sleeps after 15 idle minutes, and Claude's first call to a sleeping server fails ([ADR 0001](adr/0001-connector-hosting-and-auth.md)). cron-job.org pings the API every 10 minutes from 04:00 to 22:59 UTC, about 590 of the 750 free Render hours a month.
- **Reminder:** cron-job.org calls `/api/push/send-reminders` every 15 minutes and the API decides who gets a push. The GitHub schedule was dropped ([post-mortem](postmortems/0001-scheduler-dropped-runs.md)).
- **CI:** lint, migration check, tests against a real Postgres, Docker image build, and a web type-check and build.
- **Docs:** [README](../README.md), [deploy.md](deploy.md) (every manual setup step), ADR 0001 (hosting and auth), ADR 0002 (SM-2).

**Limits to know**

- Between 23:00 and 04:00 UTC, the first Claude call after a quiet spell can fail once. Retry it.
- No email, so forgotten passwords are reset by the admin. If a key leaks, rotate it in Render and in the app or connector.
- Speech recognition hides pronunciation mistakes.

## Recommendations for future work

Use it first: one week of daily reviews shows what is actually missing. After that, in this order.

**Make it fill itself (small, high value)**

1. End every lesson with Claude calling `save_session`, and have lesson widgets print `WORTSCHATZ` and `FEHLER` in the import format as a fallback.
2. Add a nightly database backup (`pg_dump` from GitHub Actions). Neon's free plan keeps only a short restore window.

**DevOps track (owner-built, for learning and the portfolio)**

3. CI hardening: push the image to GitHub Container Registry, and add Trivy, CodeQL and Dependabot.
4. Terraform for Render, Neon and the GitHub secrets. [deploy.md](deploy.md) maps each manual step to its resource.
5. A local Kubernetes copy (kind or k3d) synced by Argo CD.
6. Observability: API metrics into Prometheus and Grafana, one SLO with an alert (for example connector success rate), and a post-mortem of one deliberate failure.

**App features (only once a week of use says they matter)**

7. A streak with one freeze per week.
8. Grammar topics linked to the most frequent mistakes.
9. Switch from SM-2 to FSRS once the review log holds about 1,000 reviews.
10. French or Spanish: the data already carries a language code.
