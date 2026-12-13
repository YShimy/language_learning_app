# Deutsch learning app

A personal German-learning app that my Claude project can write into (lessons, mistakes, vocabulary) through a custom MCP connector. The app is small on purpose; the engineering focus is on how it is built, deployed and operated.

**Current stage: Spike 01.** Before writing any app code, this spike answers three questions that decide the architecture:

| # | Question | How it's answered |
|---|---|---|
| Q1 | Can Claude (Pro plan) call a Python MCP server hosted on Render's free tier? | Claude calls the `ping` tool and shows the result |
| Q2 | Can the server keep strangers out without building a full OAuth server? | Whether the "API key / request headers" option shows up in Claude, and calls without the key get `401` |
| Q3 | What happens when Claude calls the server while Render has put it to sleep? | Timed cold-start test, 3 runs after 20+ idle minutes |

Results go in [docs/adr/0001-connector-hosting-and-auth.md](docs/adr/0001-connector-hosting-and-auth.md).

## What's in `spike/`

| File | What it does |
|---|---|
| `main.py` | FastAPI app. `/healthz` (open) and the MCP endpoint at `/mcp/` with one tool, `ping`, which returns boot time and uptime |
| `auth.py` | Bearer API-key check (pure ASGI middleware) and the startup check for the key |
| `requirements.txt` | Fully pinned dependencies (`mcp==2.3.0`, FastAPI, uvicorn and their dependencies) |
| `Dockerfile` | `python:3.12-slim`, non-root user, uvicorn on `$PORT` |
| `smoke.sh` | Checks `/healthz` and the three auth cases against any URL |

```
Claude ──HTTPS──▶ Render (TLS ends here) ──▶ container :$PORT
                                                │
                                   BearerKeyMiddleware   ← 401 here if key is wrong
                                                │
                                          FastAPI router
                                         ┌──────┴──────┐
                                     /healthz        /mcp  (mounted MCP app)
                                                        │
                                               Host/Origin check   ← 421 if Host is wrong
                                                        │
                                                    ping tool
```

### Configuration

| Variable | Required | Meaning |
|---|---|---|
| `CONNECTOR_API_KEY` | yes | Shared secret, at least 32 characters. The app **refuses to start** without it |
| `PUBLIC_HOST` | on Render | Your `xxx.onrender.com` hostname, used for the Host-header check. Falls back to Render's `RENDER_EXTERNAL_HOSTNAME`, then `localhost` |
| `PORT` | no | Set by Render. Defaults to `8000` |
| `CONNECTOR_AUTH_DISABLED` | no | `true` turns the key check off. **Spike escape hatch only** (see step 4) |

## Run it locally

Generate a key once and keep it in your shell (never in the repo):

```bash
export CONNECTOR_API_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
```

**With Python:**

```bash
cd spike
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --port 8000
```

**With Docker:**

```bash
docker build -t deutsch-spike spike
docker run --rm -p 8000:8000 -e CONNECTOR_API_KEY deutsch-spike
```

(`-e CONNECTOR_API_KEY` with no `=value` copies the value from your shell, so the key doesn't end up in your shell history twice.)

### Test it with curl

```bash
# 1. Health check: open, no key needed → 200 {"status":"ok"}
curl -i localhost:8000/healthz

PING='{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"ping","arguments":{}}}'
H=(-H 'content-type: application/json' -H 'accept: application/json, text/event-stream')

# 2. No key → 401
curl -i -X POST localhost:8000/mcp/ "${H[@]}" -d "$PING"

# 3. Wrong key → 401
curl -i -X POST localhost:8000/mcp/ "${H[@]}" -H 'authorization: Bearer wrong' -d "$PING"

# 4. Right key → 200 and an SSE "event: message" containing booted_at / uptime_seconds
curl -i -X POST localhost:8000/mcp/ "${H[@]}" -H "authorization: Bearer $CONNECTOR_API_KEY" -d "$PING"
```

Or run all four at once: `spike/smoke.sh http://localhost:8000`.

Two things you'll see that are expected:

- `/mcp` and `/mcp/` both work. (Originally `/mcp` returned a `307` redirect, which broke Claude: see "Incident 1" below.)
- `/.well-known/oauth-*` returns `404`: there is no OAuth here, and saying so plainly stops clients from trying it.
- A request with a wrong `Host` header returns `421 Invalid Host header`. That's the DNS-rebinding protection, not a bug.

## Deploy to Render (free)

**Option A, Blueprint (uses `render.yaml`):** Dashboard → New → Blueprint → pick this repo. Render reads `render.yaml` and asks for `CONNECTOR_API_KEY` and `PUBLIC_HOST`. You won't know the hostname yet: enter a placeholder, deploy, then set `PUBLIC_HOST` to the real `xxx.onrender.com` name (the app also falls back to `RENDER_EXTERNAL_HOSTNAME`, which Render sets for you).

**Option B, by hand:** New → Web Service → this repo, then:

| Setting | Value |
|---|---|
| Language / runtime | Docker |
| Root directory | `spike` |
| Dockerfile path | `./Dockerfile` |
| Instance type | **Free** |
| Health check path | `/healthz` |
| Environment | `CONNECTOR_API_KEY` = a new key from the command above; `PUBLIC_HOST` = your `xxx.onrender.com` hostname |

Use a **different key on Render** from the one you used locally. When it's live:

```bash
CONNECTOR_API_KEY=<the Render key> spike/smoke.sh https://<your-service>.onrender.com
```

Write down for the ADR: did Render ask for a card at sign-up or for the free instance?

## Connect it in Claude

Settings → Connectors → **Add custom connector** → URL `https://<your-service>.onrender.com/mcp` (with or without the trailing slash).

- **If you see an API key / request headers option:** header `Authorization`, value `Bearer <your Render key>`. Q2 = yes.
- **If you don't:** write that down; that is the Q2 answer. To still finish Q1 and Q3, set `CONNECTOR_AUTH_DISABLED=true` on Render **temporarily**, run the tests, then delete the variable. The `ping` tool exposes nothing, but don't leave it open, and never with real data later.

Then in a chat: "Call the ping tool." Q1 answered.

## Cold-start test (Q3)

**Predict first, before testing:** when Claude calls `ping` on a sleeping service, will it (a) succeed slowly, (b) fail with an error, or (c) fail once and work on retry? Write down why.

Then 3 times: leave the service idle 20+ minutes (Render's dashboard/logs show it spun down), ask Claude to call `ping`, and record. `uptime_seconds` near 0 proves the process really restarted.

| Run | Date/time | Idle min | What Claude showed | Rough seconds | `uptime_seconds` |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |

You can also time a raw cold start without Claude: `time curl -s https://<your-service>.onrender.com/healthz`. Compare that number with what Claude experienced.

## Why it's built this way

These are the decisions worth being able to explain in an interview.

**Why `stateless_http=True`.** In stateful mode the server keeps each client's MCP session in process memory and hands the client a session ID. Render's free tier kills the process after 15 idle minutes. On wake-up the new process has never heard of that session ID, so the client's next call fails with an unknown-session error. Stateless mode treats every request on its own, so a restart in between is invisible to Claude. The cost: no server-initiated messages or long-lived streams, which a `ping`-style tool API doesn't need. It also means you could run two instances behind a load balancer without sticky sessions.

**Why `secrets.compare_digest` instead of `==`.** `==` on strings stops at the first differing character, so a wrong guess that shares a longer prefix with the real key takes slightly longer to reject. With enough measurements, an attacker can recover the key one character at a time (a timing attack). `compare_digest` takes the same time however many characters match. Over the internet the signal is tiny and noisy, but it costs nothing to remove, and reviewers look for it.

**Why the layer order (auth outermost).** The key check is added as middleware on the whole app, so it runs before routing, before the MCP transport's Host check and before any MCP code parses the request. A stranger never reaches JSON-RPC parsing, so a bug in that code isn't reachable without the key. It is also **deny by default**: only paths in `open_paths` (`/healthz`) skip the check, so a route added later is protected automatically. That's why `/docs` returns `401` too (it's also turned off).

**Why `/healthz` is open.** Render's health checker has no key. It only learns "the process is up", which is not a secret.

**Why the app refuses to start without a key (fail closed).** A missing env var should be a loud failed deploy, not a silently open endpoint. A real bug found while building this: the check was first in the middleware's `__init__`, but Starlette builds the middleware stack lazily on the **first request**, so the process started and looked healthy with no key. The check now runs at import time, before uvicorn accepts connections.

**Why pure ASGI middleware, not `@app.middleware("http")`.** The decorator uses Starlette's `BaseHTTPMiddleware`, which wraps the response body stream. The MCP transport answers with Server-Sent Events, and wrapping streamed responses is a known source of subtle bugs. A pure ASGI middleware either sends a complete `401` itself or hands the request on untouched.

**Why the key is never logged.** Logs go to Render's dashboard and often to third-party log tools, kept for days by people who aren't you. Refusals log method, path and client IP only.

**Why `allowed_hosts`.** DNS rebinding: a malicious web page can make a victim's browser resolve the attacker's domain to an address the browser can reach, then send requests there. Checking the `Host` header rejects requests not addressed to our real hostname. It matters most for servers on localhost or a private network; here it is cheap defence in depth.

**Dockerfile choices:**
- `requirements.txt` copied and installed **before** the code: Docker caches each layer, so changing `main.py` reuses the cached dependency layer and rebuilds in seconds.
- **Non-root user** (`uid 10001`): if the app is compromised, the attacker can't write to the code or the system. The code files stay owned by root, read-only to the app.
- `exec uvicorn …` in `sh -c`: the shell form is needed so `$PORT` expands; `exec` replaces the shell so uvicorn is PID 1 and gets Render's `SIGTERM` directly for a clean shutdown (measured: `docker stop` takes ~0.4 s instead of the 10 s kill timeout).
- `PYTHONUNBUFFERED=1`: logs appear in Render's log stream immediately instead of sitting in a buffer.

**Why every dependency is pinned.** `mcp` 2.x changed its API (`FastMCP` became `MCPServer`). Pinning the whole tree (`pip freeze`) means the image built next month has the same code as the one tested today.

## Incident 1: "Couldn't reach … MCP" on first connect (13 Dec 2026)

**Symptom.** Claude showed "Couldn't reach Deutsch-connector-spike MCP" right after the connector was added.

**Evidence (Render logs).**
```
GET  /.well-known/oauth-authorization-server  401
POST /mcp                                      307 Temporary Redirect
POST /mcp                                      307 Temporary Redirect
```

**Root cause.** Claude's client sends `POST /mcp`. The MCP app was mounted at `/mcp`, and Starlette's `Mount` only matches `/mcp/…`, so `/mcp` got a `307` redirect to `/mcp/`. Claude's client doesn't follow it. Worse, the redirect said `http://` (not `https://`): Render ends TLS at its proxy, and uvicorn didn't trust the proxy's `X-Forwarded-Proto` header, so the app thought the request came over plain HTTP.

**What it was *not*.** A wrong key. The auth middleware runs before routing, so a request with a bad key gets `401` before it could ever reach the redirect. A `307` proves the key was accepted.

**Fix.**
- `McpPathAlias` rewrites `/mcp` to `/mcp/` inside the app, so there's no redirect at all.
- Uvicorn runs with `--proxy-headers` and `FORWARDED_ALLOW_IPS="*"`, so any URL the app builds uses `https://`.
- `/.well-known/` paths skip the key check and return `404`, which clearly tells clients there's no OAuth here (a `401` there implied "authenticate first").

**Prevention.** Test with the real client, not only curl: curl was always called with the trailing slash, so it never hit this path. `smoke.sh` now has a no-slash check.

## Known limits of the spike

- One shared static key, no rotation, no per-user identity. Fine for a spike with one user; the ADR decides what replaces it.
- No rate limiting. A stranger can't get past the `401`, but can still make requests that wake the service and use free hours.
- No automated tests or CI yet. Those come in Phase 4 of the plan.
