# Deutsch learning app

A personal, single-user German-learning app: it stores the vocabulary and mistakes from my lessons and schedules them for review with spaced repetition (SM-2), and later my Claude project will write into it directly through an MCP connector.

The app itself is small on purpose. The engineering focus is on how it is built, tested, deployed and operated, under one constraint: **zero hosting cost, no credit card anywhere**.

**Current stage: Phase 1, thin slice.** Words, mistakes, SM-2 review and import. The connector question was settled first in [Spike 01](spike/README.md).

## What it does now

- Imports words and mistakes from a pasted lesson summary (or JSON), without creating duplicates on re-import.
- Schedules every word and mistake with SM-2 and serves the cards due now.
- Records each grade in a review log, so the algorithm can be replaced (FSRS) and progress measured later.
- Keeps everything behind one API key: deny by default, with only the health probes open.

## Architecture

```
 iPhone home-screen PWA ──HTTPS + Bearer key──▶ FastAPI (container) ──▶ PostgreSQL
 (web/, static host)                            api/                     (Neon in prod,
                                                 │                       compose locally)
                                                 ├─ /healthz  liveness, no DB
                                                 ├─ /readyz   readiness, SELECT 1
                                                 └─ /api/*    key required
```

A request passes CORS (outermost, so browser preflights get answered without the key), then the Bearer-key check, then routing. Migrations (Alembic) run when the container starts, then uvicorn takes over as PID 1.

### API

| Method and path | Purpose |
|---|---|
| `GET /api/reviews/due?limit=20` | Cards due now, words and mistakes mixed, oldest first |
| `POST /api/reviews/{word\|mistake}/{id}` | Body `{"grade": 0-5}`. Applies SM-2 and logs the review |
| `POST /api/import` | JSON: `{"words": [...], "mistakes": [...]}` |
| `POST /api/import/text` | `text/plain` lesson summary (format below). Unparseable lines come back in `skipped` |
| `GET /api/words?q=`, `GET /api/mistakes`, `GET /api/stats` | Browse and count |

Text import format. Any other text is ignored, so a whole lesson report can be pasted as is:

```
WORTSCHATZ
der Vater, die Väter = father | Mein Vater ist Lehrer.
fahren = to drive
FEHLER
- "Ich habe [ein] Bruder." -> Ich habe einen Bruder. -> Masculine accusative: ein → einen.
```

### Web app (`web/`)

A Vite PWA in plain TypeScript (no framework), saved to the iPhone home screen. Four screens: **Review** (English or wrong sentence on the front, tap to reveal, grade Again / Hard / Good / Easy = SM-2 grades 1 / 3 / 4 / 5), **Import** (paste a lesson report), **Words** (searchable, der/die/das coloured), **Settings** (API URL and key, stored only on the device).

The service worker caches the app shell only, never API responses, so the due list is always fresh. If a request takes more than 3 seconds the app shows "Waking the server" instead of looking frozen, because a free host can sleep.

## Stack

| Layer | Choice |
|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, psycopg 3 |
| Database | PostgreSQL 16 (Neon free tier planned for production) |
| Container | `python:3.12-slim`, non-root, pinned dependencies, Docker `HEALTHCHECK` |
| Web | Vite 8, TypeScript, vite-plugin-pwa (Workbox service worker) |
| CI | GitHub Actions. API: ruff, migration drift check (`alembic check`), pytest against a real Postgres, image build. Web: type-check and build |
| Hosting | Not chosen yet. Waiting on the Spike 01 cold-start result. Config comes only from env vars, so any container host works |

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
npm run dev                      # http://localhost:5173, then open Settings: URL http://localhost:8000 and your API_KEY
```

`VITE_API_URL` sets the default API URL at build time; Settings can override it on the device.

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
| `API_KEY` | yes | At least 32 characters. The app **refuses to start** without it |
| `CORS_ORIGINS` | no | Comma-separated browser origins allowed to call the API. Default `http://localhost:5173` |
| `PORT` | no | Default `8000`. Most hosts set it |

### Teardown

```bash
docker compose down -v           # -v also deletes the local database volume
```

## Design decisions

- **SM-2 for scheduling**, kept as pure functions in `api/app/srs.py` with a review log next to it. See [ADR 0002](docs/adr/0002-phase-1-scheduling-and-data.md).
- **Real Postgres in tests, not SQLite.** The schema relies on Postgres features (`NULLS NOT DISTINCT`, `timestamptz`), and the tests run the Alembic migrations, so the migrations are tested too.
- **Liveness and readiness are separate.** `/healthz` never touches the database: Neon suspends idle compute, and a host shouldn't restart a healthy container because the database is waking up.
- **Migrations at container start.** Simple and correct for one instance. With more than one replica they would move to a separate release step, so two containers never migrate at once.
- **Fail closed.** Settings are validated at import time, so a missing key is a failed deploy, not an open endpoint.

## Known limitations

- One shared static key and one user. Fine for a personal app; not a multi-user design.
- No rate limiting.
- The image is built in CI but not pushed or deployed yet (Phase 4).
- Times are UTC. A card due "tomorrow" is due 24 hours after the review, not at local midnight.

## Roadmap

Full plan in the project files. In short: 1 core app (now) → 2 Claude connector → 3 voice and reminders → 4 Docker, CI/CD, Terraform → 5 Kubernetes, Argo CD, monitoring → 6 more languages.
