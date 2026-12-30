# Deploying by hand

**Live (Dec 2026):** web app https://deutsch-web-ekcx.onrender.com, API https://deutsch-api-gcpv.onrender.com (Render adds a random suffix to the service name; your URLs will differ). Database: Neon project `deutsch`, AWS us-west-2.

The production setup, step by step, done in dashboards. It is written so each step maps to one Terraform resource later (Render and Neon both have providers): the "Terraform later" column says which.

```
iPhone PWA ──▶ deutsch-web (Render static, CDN)
     │
     └─HTTPS + key──▶ deutsch-api (Render free web service, Docker) ──TLS──▶ Neon Postgres (free)
Claude connector ──HTTPS + key──▶ deutsch-api /mcp
cron-job.org ──HTTPS──▶ deutsch-api /healthz (keep-alive, no key)
cron-job.org ──HTTPS + CRON key──▶ deutsch-api /api/push/send-reminders
```

## 1. Secrets (generate locally, never commit)

```bash
python3 -c "import secrets; print('API_KEY=' + secrets.token_urlsafe(32))"
python3 -c "import secrets; print('CONNECTOR_API_KEY=' + secrets.token_urlsafe(32))"
python3 -c "import secrets; print('CRON_API_KEY=' + secrets.token_urlsafe(32))"
cd api && python -m app.push --generate-keys    # VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY
```

## 2. Steps

| # | Where | What | Terraform later |
|---|---|---|---|
| 1 | Neon | Create project `deutsch`, region closest to the Render region, Postgres 16+. Copy the **pooled** connection string (host contains `-pooler`), keep `sslmode=require` | `neon_project` |
| 2 | Render | New → Blueprint → this repo. Render reads `render.yaml` and creates `deutsch-api` and `deutsch-web`. If a Blueprint is already connected (it was, from the spike), merging a changed `render.yaml` creates the new services automatically; `deutsch-api` fails its first deploy until step 3, by design (no `API_KEY`, no start) | `render_web_service`, `render_static_site` |
| 3 | Render, `deutsch-api` | Env: `DATABASE_URL` (step 1), `API_KEY`, `CONNECTOR_API_KEY`, `CRON_API_KEY`, `VAPID_*`, `VAPID_SUBJECT=mailto:<your address>` (or a bare https origin such as `https://example.com`; a URL with a path is cut to its origin), `CORS_ORIGINS=https://deutsch-web-<suffix>.onrender.com` | env vars on the service |
| 4 | Render, `deutsch-web` | Env: `VITE_API_URL=https://deutsch-api-<suffix>.onrender.com`, then redeploy (it's baked in at build time) | env vars on the site |
| 5 | GitHub repo secrets | `API_URL` and `API_KEY` are only needed for the manual fallback workflows (reminder, keepalive); the schedule itself lives in cron-job.org (step 5b) | `github_actions_secret` |
| 5b | [cron-job.org](https://cron-job.org) (free account) | Job 1 `deutsch keep-alive`: `GET https://deutsch-api-<suffix>.onrender.com/healthz`, every 10 min, only hours 04–22 UTC (set the account time zone to UTC). Job 2 `deutsch reminders`: `POST https://deutsch-api-<suffix>.onrender.com/api/push/send-reminders`, every 15 min, all day, header `Authorization: Bearer <CRON_API_KEY>`. Enable "notify on failure". | (manual, no provider) |
| 6 | Claude | Settings → Connectors: change the connector URL to `https://deutsch-api-<suffix>.onrender.com/mcp`, API key = `CONNECTOR_API_KEY` | (manual, no API) |
| 7 | iPhone | Open the web URL in Safari → Share → Add to Home Screen → open it → "Sign up" says sign-up is not open yet → open `<web URL>/#/setup`, paste `API_KEY`, choose your username and password (this opens sign-up for others) → Settings → Daily reminder on | (manual) |

The API runs `alembic upgrade head` on every start (Render's pre-deploy command is paid-only).

## 3. Check it

```bash
curl https://deutsch-api-<suffix>.onrender.com/healthz    # {"status":"ok"}  (may take ~1 min if asleep)
curl https://deutsch-api-<suffix>.onrender.com/readyz     # {"status":"ok"}  = Neon reachable
curl -o /dev/null -w "%{http_code}\n" https://deutsch-api-<suffix>.onrender.com/api/stats   # 401 without key
```

Then in Claude: "Call get_today_plan". In cron-job.org, open job 2's history: expect HTTP 200 with `{"sent":…,"not_yet":…}`. The key must NOT work elsewhere: `curl -H "Authorization: Bearer <CRON_API_KEY>" …/api/stats` returns 401.

## 4. Free-tier budget

- Render free: 750 instance-hours/month across all free services on the account. The cron-job.org keep-alive (every 10 min, [manual fallback](../.github/workflows/keepalive.yml)) keeps the API awake 04:00 to 22:59 UTC (06:00 to 00:59 Cairo), about 19 h/day ≈ 590 h/month. Outside that window the 15-minute reminder job may wake it briefly (each wake costs ~15 min of instance time). Keep any other free web service suspended. See ADR 0001 for why.
- Neon free: compute suspends after 5 idle minutes and wakes on the next query (first query slower).
- Render static sites don't use instance hours.
- Google Text-to-Speech (optional, §5): the free tier covers 1 million characters a month of Chirp 3 HD or Neural2 voices. Each clip is stored in `tts_clips` and synthesised once, so after the first listen of a word or sentence it costs nothing. The API also stops at `TTS_MONTHLY_CHARS` (default 600,000) characters a month.

## 4b. Second web host (Vercel)

For networks that can't reach `onrender.com` ([ADR 0004](adr/0004-second-web-host.md)). Vercel serves the web app and passes `/api` on to Render, so the phone only talks to `*.vercel.app`.

1. [vercel.com](https://vercel.com) → sign up with GitHub (Hobby plan) → **Add New → Project** → import this repo.
2. Set **Root Directory** to `web`. Without it Vercel looks at `api/` and tries to run it as its own functions. Everything else comes from `web/vercel.json`; no environment variables.
3. Deploy. Check `<vercel URL>/healthz`: `{"status":"ok"}`. Every push to `main` deploys again.

If the API's address changes, change it in `web/vercel.json` too.

## 5. Natural voice (optional)

The phone's built-in German voice sounds robotic. With a Google Cloud key, every Listen button plays a Google neural voice instead. Without one, the app keeps using the phone's voice.

1. Go to [console.cloud.google.com](https://console.cloud.google.com), create a project (e.g. `deutsch-tts`), and turn on billing. Google requires billing even for the free tier.
2. **APIs & Services → Library → "Cloud Text-to-Speech API" → Enable.**
3. **APIs & Services → Credentials → Create credentials → API key.** Edit the key: under *API restrictions* choose **Restrict key → Cloud Text-to-Speech API**. The key then can't be used for anything else.
4. **Cap the cost.** *APIs & Services → Cloud Text-to-Speech API → Quotas* → lower the per-minute quota (characters or requests, whichever the page lists) to a small number. Then *Billing → Budgets & alerts* → add a budget of 1 (in your currency) with email alerts. A budget only warns you; the quota and the app's own `TTS_MONTHLY_CHARS` limit are what actually stop spending.
5. In Render, open **deutsch-api → Environment**, add `GOOGLE_TTS_API_KEY` with the key, and save. The service redeploys by itself.
6. Check: Settings in the app should say "Voice: natural". Tap *Test the voice*.

The key stays on the server: the app asks the API for audio, and the API calls Google. Never put the key in the web app, a commit, or a chat.

## Rollback

Render keeps previous deploys: service → Events → pick the last good deploy → Rollback. A rollback does **not** undo a database migration.

**Migration 0015 (accounts) changes existing tables**, so code from before it can't run on the new schema. It copies every table it touches to the schema `backup_0014` first, in the same transaction, so a failure leaves the database exactly as it was. To go back on purpose, run `alembic downgrade 0014` with the new code and the production `DATABASE_URL`, then roll back the service. That keeps the owner's progress and deletes other users' progress, because the old schema has no place for it. Once the new version has proved itself, free the space with `DROP SCHEMA backup_0014 CASCADE;` in the Neon SQL editor.

## The owner's login

`API_KEY` is the master key. In the app, `<web URL>/#/setup` asks for it and sets the owner's username and password; use it the first time and whenever the password is forgotten. It ends every other session of the owner. Never put the password or its hash in the repository, a migration or a log.
