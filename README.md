# Deutsch learning app

A German-learning app with one shared course (Pre-A1 to A2) and personal progress for each user: it schedules every word and mistake for review with spaced repetition (SM-2). My Claude project writes the lessons and my own mistakes into it through an MCP connector.

The app itself is small on purpose. The engineering focus is on how it is built, tested, deployed and operated, under one constraint: **zero hosting cost, no credit card anywhere**.

**Current stage: Phase 3, live on Render.** Feature summary and future work: [docs/FEATURES.md](docs/FEATURES.md). Words, mistakes, SM-2 review, import, the Claude connector (MCP) at `/mcp`, listening and speaking practice, and a daily push reminder. The connector's hosting and auth were tested first in [Spike 01](spike/README.md).

## What it does now

- Imports words and mistakes from a pasted lesson summary (or JSON), without creating duplicates on re-import.
- Schedules every word and mistake with SM-2 and serves the cards due now.
- Records each grade in a review log, so the algorithm can be replaced (FSRS) and progress measured later.
- Lets Claude read due reviews and save each session's words and mistakes through an MCP connector, so nothing is copy-pasted.
- Reads the German aloud with the browser's own speech synthesis (no paid service). Speaking practice was removed: it does not work reliably on iPhone.
- Tracks a daily goal (answers per day, adjustable in the app) and a streak with an automatic freeze (earned every 7th day of a streak, at most 2 kept, used on a missed day), and sends a daily reminder plus a "streak at risk" warning, both skipped once the goal is met.
- Has accounts: open sign-up with a username and password, "remember me", and words, schedule, streak and reminders per user ([ADR 0003](docs/adr/0003-accounts.md)).
- Denies by default: only the health probes, the login endpoints and the widget's vocabulary cards are open.

## Architecture

```
 iPhone home-screen PWA ──HTTPS + session ────▶ FastAPI (container) ──▶ PostgreSQL
 (web/, static host)                            api/                     (Neon in prod,
                                                 │                       compose locally)
                                                 ├─ /healthz  liveness, no DB
                                                 ├─ /readyz   readiness, SELECT 1
                                                 ├─ /api/*    login required (web app)
 Claude (Deutsch project) ──HTTPS + Bearer key──▶└─ /mcp       key required (MCP, stateless)
```

A request passes CORS (outermost, so browser preflights get answered without the key), then a body-size limit, then the front door (`app/auth.py`: a known key or a session-shaped token), then routing, where `app/identity.py` looks up whose session it is and every query is limited to that user. Migrations (Alembic) run when the container starts, then uvicorn takes over as PID 1.

### API

| Method and path | Purpose |
|---|---|
| `GET /api/auth/status`, `POST /api/auth/signup`, `/login` | Open: is sign-up open, create an account, get a session token |
| `POST /api/auth/logout`, `/password`, `/delete-account`, `GET /api/auth/me` | One's own account |
| `GET /api/admin/users`, `POST …/{id}/reset-password`, `DELETE …/{id}`, `PUT /api/admin/settings` | Admin only: who uses the app and their streak, a new password, delete a user, open or close sign-up |
| `POST /api/auth/claim` | The owner sets a username and password; needs `API_KEY` |
| `GET /api/reviews/due?limit=20` | Cards due now, words and mistakes mixed, oldest first |
| `POST /api/reviews/{word\|mistake}/{id}` | Body `{"grade": 0-5}`. Applies SM-2 and logs the review |
| `GET /api/session?limit=20&extra=false` | A mixed exercise session for the web app (answers included: checking happens in the app, and cheating only fools yourself) |
| `POST /api/session/results` | First-attempt results per item; maps to SM-2 grades and logs exercise type and outcome |
| `POST /api/import` | JSON: `{"words": [...], "mistakes": [...]}` |
| `GET /api/progress`, `PUT /api/settings` | Daily goal, streak, freezes, last 7 days; change the goal, time zone and streak-warning hour |
| `POST /api/push/subscribe`, `/unsubscribe`, `/send-reminders` | Web Push reminders (see below) |
| `POST /api/import/text` | `text/plain` lesson summary (format below). Unparseable lines come back in `skipped` |
| `GET /api/words?q=`, `PUT /api/words/{id}/star`, `GET /api/mistakes`, `GET /api/stats` | Browse (words come with strength, difficulty and star) and count |

Text import format. Any other text is ignored, so a whole lesson report can be pasted as is:

```
WORTSCHATZ
der Vater, die Väter = father | Mein Vater ist Lehrer.
fahren = to drive
FEHLER
- "Ich habe [ein] Bruder." -> Ich habe einen Bruder. -> Masculine accusative: ein → einen.
```

### Web app (`web/`)

A Vite PWA in plain TypeScript (no framework), saved to the iPhone home screen. Six screens: **Üben** (practice session), **Sprechen** (conversation practice), **Kurs** (the course plan), **Wörter** (the vocab book), **Grammatik** (the grammar book), **Settings** (Appearance: System / Light / Dark, remembered on the device; also links to Import, to paste a lesson report; account: change password, log out). Without a login the app shows only Log in / Sign up.

**Practice session:** the API builds a mixed set of exercises from what is due (`GET /api/session`): multiple choice both ways, listen-and-choose, listen-and-type, der/die/das, fill the gap (choose or type), type the German, put the sentence in order, match pairs, and for your mistakes "which sentence is correct" and "fix it". New words get recognition exercises; as an item is answered correctly the exercises move to typing and sentence building. The app checks your answer: small typos and missing umlauts pass but the difference is shown; a wrong or missing article always fails; "I was right" overrides. The first attempt at each item becomes its SM-2 grade (wrong 1, typo 3, recognised 4, produced from memory 5) through `POST /api/session/results`; a wrong answer is asked again once at the end of the session without being graded twice. "Keep going" serves your shakiest items when nothing is due. 🔊 reads German aloud (speech synthesis); there is no speaking practice.

**Vocab book (Wörter tab):** every word, grouped by lesson, word type, article or strength, with search and Starred / Difficult filters. Each entry shows the coloured article, plural, translation, 🔊, a star, how well you know it (New / Learning / Strong, from the review schedule), a Difficult flag (failed twice in 60 days, or a hard card for the scheduler) and its example sentence with a translation. "Practise this lesson" runs a session on that lesson's words. API: `GET /api/words`, `PUT /api/words/{id}/star`, `GET /api/session?topic=`.

**Grammar book (Grammatik tab, Book):** chapters written by the Claude project through the connector (`save_grammar_chapter`), stored as typed blocks (decision flow for *when to use* a case, rules, tables, cues, examples), rendered with a colour per case plus its name. Mistakes link to a chapter by slug; a wrong answer shows "Read: <chapter>" and a chapter can drill its linked mistakes. Format and the prompt for the Claude project: [docs/grammar-format.md](docs/grammar-format.md). API: `GET /api/grammar`, `GET/PUT /api/grammar/{slug}`, `GET /api/session?chapter=`.

**Grammar practice (Grammatik tab, Practice):** 22 A1 topics with 12 exercises each (264), seeded by migration `0010` from `api/migrations/data/0010_a1_grammar_drills.json`. Each topic shows the rule in brief, then asks: choose the gap, type the gap, put in order, fix the mistake, translate. "Mixed practice" takes one exercise from every learned topic, weakest first. A topic is *solid* when at least 80% of its exercises were right the last time. Each exercise has its own SM-2 schedule that only decides what a round asks next (due again, then never asked, then shakiest): grammar never joins the daily due reviews, but its answers count towards the daily goal. Typed answers are judged more strictly than vocabulary (`checkGrammar` in `web/src/check.ts`): a wrong ending or stem vowel is wrong even if it is one letter off. New topics come from the Deutsch chat through `save_grammar_practice`. API: `GET /api/drills`, `GET/PUT /api/drills/{slug}`, `GET /api/session?drill=<slug>` or `drill=mixed`.

**Conversation practice (Sprechen tab):** three exercises opened by choice; none of them creates a due review or counts towards the daily goal, streak or reminders. Code: `api/app/talk.py`, `web/src/talk.ts`.

- *Missions:* one role-play per lesson (35 for A1, seeded by migration `0012` from `api/migrations/data/0012_a1_conversation.json`; 39 for A2, from `0013`) with goals and useful phrases. There is no paid API, so the talking happens in Claude's voice mode: the app copies a self-contained prompt into a Claude chat, and at the end Claude calls `finish_mission`, which stores the feedback and saves the mistakes for normal review. Without the connector (every user but the owner), any AI app with a voice mode works: it prints the mistakes in the import format and the user marks the mission as done. Home suggests the latest open mission.
- *Say it aloud:* an English sentence, a countdown (4 to 12 seconds by length), then the German is read aloud and you grade yourself. Sentences are the examples of known words plus the translate and reorder exercises of learned grammar topics. Ratings live in `aloud_answers`, apart from the words' SM-2 schedule; missed sentences come first next round.
- *Listening:* 12 two-person dialogues (same migration) read by the device's own German voices, two different ones if it has them. Questions first, transcript after answering.

API: `GET /api/missions`, `GET/PUT /api/missions/{slug}`, `POST /api/missions/{slug}/done`, `GET /api/dialogues`, `GET/PUT /api/dialogues/{slug}`, `POST /api/dialogues/{slug}/result`, `GET /api/aloud`, `POST /api/aloud/answers`.

**Course (Kurs tab):** the course plan (Pre-A1 to A2.2, lessons 1-74, seeded by migrations `0008` and `0011` from the outline the Deutsch chat follows) grouped by level and unit. Each lesson is *planned* (not written yet), *ready* (it has words from `save_unit` or grammar exercises: **Learn**) or *learned* (**Revise** practises its words, matched by lesson number, plus mistakes linked to its grammar chapter; a lesson with few words is topped up with its grammar exercises). The A2 lessons (36-74) are already written: migration `0013` stages their words, chapters, grammar practice, missions and dialogues from `api/migrations/data/0013_a2_lessons.json`, so they start as *ready*. Checkpoints revise their lesson range. Staged words enter the review pool only on Learn, so reviews, stats and reminders never see them before. `get_today_plan` names `next_to_prepare` so the chat always knows what to write next; `get_course` lists the plan. Zero cost: the chat writes the content, no paid API. Setup and the prompt for the chat: [docs/course-prompt.md](docs/course-prompt.md). API: `GET /api/units`, `GET /api/units/{id}`, `PUT /api/units`, `POST /api/units/{id}/learn`, `GET /api/session?lesson=`.

**Goal and streak:** the home screen shows the streak, a goal ring, the last seven days and a stepper for the goal (5 to 100 answers; a matching round counts as five). The goal is judged per day in the phone's time zone and past days keep the goal they had. The streak is computed from the history of days that met the goal (`api/app/progress.py`), so it can't drift.

**Daily reminder:** Settings → Daily reminder subscribes the device to Web Push (VAPID) with its time zone and chosen hour. A cron-job.org job (every 15 min, with a key that works on this one endpoint only; the GitHub schedule was dropped, see [post-mortem 0001](docs/postmortems/0001-scheduler-dropped-runs.md)) calls `POST /api/push/send-reminders`, which sends the daily reminder at most once per local day, after the chosen hour, while the goal is unmet, and a streak warning at most once per day after the streak-warning hour (default 21:00) when there is a streak to lose; one run never sends both. Expired subscriptions (404/410 from the push service) are deleted. On iPhone, push only works once the app is added to the Home Screen (iOS 16.4+).

The service worker caches the app shell only, never API responses, so the due list is always fresh. If a request takes more than 3 seconds the app shows "Waking the server" instead of looking frozen, because a free host can sleep.

### Claude connector (`/mcp`)

Same service, same database, mounted at `/mcp` in stateless mode (a free host restarts the process when idle, so no session can live in memory). Tools:

| Tool | Use |
|---|---|
| `get_today_plan` | Start of a session: due count, up to 10 due items, most frequent mistakes, reviews done today |
| `get_due_reviews` | Due cards, oldest first |
| `save_session` | End of a session: new words and mistakes in one call (same upsert rules as import) |
| `save_grammar_practice` | Create or replace a grammar-practice topic with its exercises |
| `get_mission`, `finish_mission` | Run a conversation mission; report its goals, feedback and mistakes |
| `save_mission`, `save_dialogue` | Create or replace a lesson's mission or listening dialogue |
| `search_words` | Check whether a word is already known |
| `get_progress` | Reviews and passes per day |

Add it in Claude under Settings → Connectors → Add custom connector, URL `https://<host>/mcp`, API key auth with header `Authorization` and the value of `CONNECTOR_API_KEY` (or `API_KEY`). `/.well-known/*` returns 404 so Claude doesn't attempt OAuth, and a wrong `Host` header gets 421 (DNS-rebinding protection).

## Stack

| Layer | Choice |
|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, psycopg 3 |
| Database | PostgreSQL 16 (Neon free tier planned for production) |
| Container | `python:3.12-slim`, non-root, pinned dependencies, Docker `HEALTHCHECK` |
| Web | Vite 8, TypeScript, vite-plugin-pwa (Workbox service worker) |
| CI | GitHub Actions. API: ruff, migration drift check (`alembic check`), pytest against a real Postgres, image build. Web: type-check and build |
| Hosting | Live: Render free (API, Docker) + Render static site (web) + Neon (Postgres), set up by hand from [docs/deploy.md](docs/deploy.md) and [`render.yaml`](render.yaml). Config comes only from env vars, so any container host works |

## Running it

### Prerequisites

Docker with Compose v2. For running the tests without Docker: Python 3.12+ and a local PostgreSQL.

### With Docker Compose

```bash
export API_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
docker compose up --build
```

Then:

```bash
curl localhost:8000/readyz                                  # {"status":"ok"}
curl -X POST localhost:8000/api/import/text \
  -H "authorization: Bearer $API_KEY" -H 'content-type: text/plain' \
  --data-binary $'WORTSCHATZ\ndas Haus, die Häuser = house'
curl localhost:8000/api/reviews/due -H "authorization: Bearer $API_KEY"
```

### Web app

```bash
cd web
npm ci
VITE_API_URL=http://localhost:8000 npm run dev   # http://localhost:5173, then open #/setup with your API_KEY
```

`VITE_API_URL` sets the default API URL at build time (without it, the live API). Settings can override it on the device under "Server address".

### Tests

```bash
cd api
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
createdb deutsch_test            # or point TEST_DATABASE_URL at any empty Postgres database
pytest                           # migrates the database down and up, then runs the API tests
ruff check . && ruff format --check .
```

### Configuration

| Variable | Required | Meaning |
|---|---|---|
| `DATABASE_URL` | yes | `postgres://…` or `postgresql://…` (normalised to the psycopg 3 driver) |
| `API_KEY` | yes | At least 32 characters. The app **refuses to start** without it. Acts for the owner, and sets the owner's login |
| `CONNECTOR_API_KEY` | no | Separate key for the Claude connector, so the phone's key and Claude's key can be rotated independently. Either key is accepted |
| `PUBLIC_HOST` | in production | Public hostname, for the MCP `Host` check. Falls back to `RENDER_EXTERNAL_HOSTNAME`, then `localhost` |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` | for reminders | Generate with `python -m app.push --generate-keys` (in `api/`). Reminders are off until all three VAPID vars are set |
| `VAPID_SUBJECT` | for reminders | `mailto:` address or `https://` URL push services can contact |
| `CORS_ORIGINS` | no | Comma-separated browser origins allowed to call the API. Default `http://localhost:5173` |
| `PORT` | no | Default `8000`. Most hosts set it |

### Teardown

```bash
docker compose down -v           # -v also deletes the local database volume
```

## Design decisions

- **Accounts:** shared course, personal progress, opaque sessions. See [ADR 0003](docs/adr/0003-accounts.md).
- **SM-2 for scheduling**, kept as pure functions in `api/app/srs.py` with a review log next to it. See [ADR 0002](docs/adr/0002-phase-1-scheduling-and-data.md).
- **Real Postgres in tests, not SQLite.** The schema relies on Postgres features (`NULLS NOT DISTINCT`, `timestamptz`), and the tests run the Alembic migrations, so the migrations are tested too.
- **Liveness and readiness are separate.** `/healthz` never touches the database: Neon suspends idle compute, and a host shouldn't restart a healthy container because the database is waking up.
- **Migrations at container start.** Simple and correct for one instance. With more than one replica they would move to a separate release step, so two containers never migrate at once.
- **Fail closed.** Settings are validated at import time, so a missing key is a failed deploy, not an open endpoint.

## Known limitations

- No email, so a forgotten password is reset by the admin.
- Throttles (login, sign-up, voice clips) are in memory: right for one instance only.
- The image is built in CI but not pushed or deployed yet (Phase 4).
- Times are UTC. A card due "tomorrow" is due 24 hours after the review, not at local midnight.

## Roadmap

Full plan in the project files. In short: 1 core app (now) → 2 Claude connector → 3 voice and reminders → 4 Docker, CI/CD, Terraform → 5 Kubernetes, Argo CD, monitoring → 6 more languages.
