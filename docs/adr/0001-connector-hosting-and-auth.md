# ADR 0001: Connector hosting and authentication

- **Status:** Accepted
- **Date:** 2026-12-14
- **Deciders:** Youssef

## Context

The app needs a remote MCP server that my Claude Pro project can call as a custom connector, so lessons, mistakes and vocabulary can be written into the app. Constraints: zero hosting cost, one user, Python (FastAPI) backend, and personal learning data that strangers must not read or write.

Facts checked before the spike (12 Dec 2026, re-check if this ADR is revisited):

- Custom connectors are available on Pro; the URL must be HTTPS on port 443.
- Connector sign-in options are "No sign-in", "OAuth" and "API key". The API-key option is documented as a beta for a limited set of organizations.
- Claude's outbound requests come from `160.79.104.0/21`.
- Render free web services sleep after 15 idle minutes, take about a minute to wake, and get 750 free hours a month.

Spike code: `spike/` (see README).

## What I measured

<!-- Facts only. Leave blank rather than guess. -->

**Q1. Can Claude reach an MCP server on Render free?**
- Result: **Yes**, after one fix (see Incident 1 in the README).
- Evidence: after PR #2 was deployed, Render logs show `POST /mcp` → `200 OK` from `160.79.106.168` and `160.79.106.185` (14 Dec). Those are inside Claude's documented egress range `160.79.104.0/21`, so the calls really came from Claude.
- First attempt (13 Dec) failed with "Couldn't reach … MCP": `POST /mcp` got a `307` redirect (to an `http://` URL) that Claude doesn't follow. Fixed by serving `/mcp` without a redirect and trusting Render's proxy headers.
- Still to record: what Claude showed for `ping` (`booted_at`, `uptime_seconds`).

**Q2. Can I keep strangers out without a full OAuth server?**
- Did the API key / request headers option appear in my Claude account? **Yes.** Chose `Authorization: Bearer` and pasted the bare key; Claude adds the `Bearer ` prefix.
- No key → **401** (checked against the live service, 13 Dec)
- Wrong key → **401** (same)
- Right key → **200** (Claude's calls in the logs above)
- OAuth discovery (`/.well-known/oauth-authorization-server`) → `404` after PR #2 (was `401`), so Claude isn't pushed into an OAuth flow.

**Q3. What happens on a cold start?**
- My prediction before testing (a / b / c) and why:

| Run | Date/time | Idle min | What Claude showed | Rough seconds | `uptime_seconds` |
|---|---|---|---|---|---|
| 1 | 2026-12-14 | n/a | `ping` worked | fast | n/a: **not a cold start**, merges to `main` had just redeployed the spike |
| 2 | 2026-12-14 12:48Z | 20+ | First call failed: "MCP server still connecting". Retry worked | server booted ~10 s after the first call | |
| 3 | not run | | | | |

Run 2 is the one real cold start. One run, but the result is unambiguous: Claude's connector client gives up before a sleeping Render free service finishes waking, so the first tool call of a session fails and a retry works (option c).

- Raw cold start with `time curl …/healthz`:
- Was my prediction right? What did I learn?

**Render account:** card required at sign-up / for the free instance? yes / no

**Side finding:** before PR #2, logs showed Render-internal IPs (`10.x`) as the client. With `--proxy-headers`, uvicorn now logs the real client IP, which is what made the Claude-range check above possible. That also makes an IP allowlist on `160.79.104.0/21` a realistic second layer if ever needed.

## Options considered

<!-- Keep the ones that matter given the results above. One line on pros/cons each. -->

Hosting:
1. Render free, accept cold starts
2. Render free plus a scheduled keep-alive ping (24/7 ≈ 720 of 750 free hours)
3. Another host (Fly.io, Koyeb, Google Cloud Run): check current free terms
4. Paid always-on instance

Auth:
1. Static API key in a header (needs the API-key option in Claude)
2. OAuth (the MCP SDK has auth-server support; real work)
3. IP allowlist for `160.79.104.0/21` plus a key
4. No sign-in (only acceptable with no personal data; rejected long-term)

## Decision

Host the API (REST + MCP connector in one service) on **Render free**, with a **scheduled keep-alive** that calls `/healthz` every 5 minutes during waking hours, so Claude never meets a sleeping service. Authenticate with **static Bearer keys** (Q2: the API-key option is available on my account), with a separate key for the connector. The spike service is retired: its job is done, and two always-awake free services wouldn't fit in 750 free hours.

## Consequences

**Good:** zero cost, no card; the first tool call of a study session works; one service to operate.

**Bad:** the keep-alive is a workaround, not a fix. It spends free hours on purpose: 19 hours a day ≈ 590 h/month of the 750, leaving ~160 h for everything else on the account. Outside the window (01:00 to 06:00 Cairo time) the first call after idling still fails once. GitHub Actions schedules are best-effort and can run late, so a gap can still occasionally let the service sleep. GitHub disables scheduled workflows in a repository with no activity for 60 days.

**Risks and what would make me revisit:**
- Render changes its free tier (hours, sleep time) → re-measure, or move: the app is one Docker image configured by env vars.
- Failed first calls show up even inside the window → shorten the interval or move the keep-alive to a more punctual scheduler.
- Claude's API-key connector option is withdrawn (it is a beta) → OAuth, a real piece of work.
- Static keys never rotate by themselves → rotate by hand if one leaks; a second key lets the phone and Claude rotate independently.
