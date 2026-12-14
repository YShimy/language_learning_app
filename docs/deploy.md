# Deploying by hand

The production setup, step by step, done in dashboards. It is written so each step maps to one Terraform resource later (Render and Neon both have providers): the "Terraform later" column says which.

```
iPhone PWA ──▶ deutsch-web (Render static, CDN)
     │
     └─HTTPS + key──▶ deutsch-api (Render free web service, Docker) ──TLS──▶ Neon Postgres (free)
Claude connector ──HTTPS + key──▶ deutsch-api /mcp
GitHub Actions (hourly) ──HTTPS + key──▶ deutsch-api /api/push/send-reminders
```

## 1. Secrets (generate locally, never commit)

```bash
python3 -c "import secrets; print('API_KEY=' + secrets.token_urlsafe(32))"
python3 -c "import secrets; print('CONNECTOR_API_KEY=' + secrets.token_urlsafe(32))"
cd api && python -m app.push --generate-keys    # VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY
```

## 2. Steps

| # | Where | What | Terraform later |
|---|---|---|---|
| 1 | Neon | Create project `deutsch`, region closest to the Render region, Postgres 16+. Copy the **pooled** connection string (host contains `-pooler`), keep `sslmode=require` | `neon_project` |
| 2 | Render | New → Blueprint → this repo. Render reads `render.yaml` and creates `deutsch-api` and `deutsch-web` | `render_web_service`, `render_static_site` |
| 3 | Render, `deutsch-api` | Env: `DATABASE_URL` (step 1), `API_KEY`, `CONNECTOR_API_KEY`, `VAPID_*`, `VAPID_SUBJECT=mailto:<your address>`, `CORS_ORIGINS=https://deutsch-web.onrender.com` | env vars on the service |
| 4 | Render, `deutsch-web` | Env: `VITE_API_URL=https://deutsch-api.onrender.com`, then redeploy (it's baked in at build time) | env vars on the site |
| 5 | GitHub repo secrets | `API_URL=https://deutsch-api.onrender.com` (keep-alive and reminder), `API_KEY` (reminder) | `github_actions_secret` |
| 6 | Claude | Settings → Connectors: change the connector URL to `https://deutsch-api.onrender.com/mcp`, API key = `CONNECTOR_API_KEY` | (manual, no API) |
| 7 | iPhone | Open the web URL in Safari → Share → Add to Home Screen → open it → Settings: API URL + `API_KEY` → Daily reminder on | (manual) |

The API runs `alembic upgrade head` on every start (Render's pre-deploy command is paid-only).

## 3. Check it

```bash
curl https://deutsch-api.onrender.com/healthz    # {"status":"ok"}  (may take ~1 min if asleep)
curl https://deutsch-api.onrender.com/readyz     # {"status":"ok"}  = Neon reachable
curl -o /dev/null -w "%{http_code}\n" https://deutsch-api.onrender.com/api/stats   # 401 without key
```

Then in Claude: "Call get_today_plan". In GitHub: Actions → reminder → Run workflow, expect `{"sent":…}` in the log.

## 4. Free-tier budget

- Render free: 750 instance-hours/month across all free services on the account. The [keep-alive](../.github/workflows/keepalive.yml) keeps the API awake 04:00 to 22:59 UTC (06:00 to 00:59 Cairo), about 19 h/day ≈ 590 h/month. Outside that window the hourly reminder run may wake it briefly. Keep any other free web service suspended. See ADR 0001 for why.
- Neon free: compute suspends after 5 idle minutes and wakes on the next query (first query slower).
- Render static sites don't use instance hours.

## Rollback

Render keeps previous deploys: service → Events → pick the last good deploy → Rollback. A rollback does **not** undo a database migration; migrations so far only add tables.
