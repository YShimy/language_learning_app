# ADR 0004: A second web host that also proxies the API

**Status:** accepted, 2026-12-30

## Context

From 29 December 2026 the owner could not open anything on `onrender.com`: not on Wi-Fi, not on mobile data, and not with a VPN app. Probes from the US answered in under half a second throughout, and Render's status page showed no incident. The cause is not proven. It lies between the user's networks and Render, where neither side can be changed or inspected from here.

Moving only the web app would not help, because the phone would still call the API on `onrender.com`.

## Decision

Serve the web app from Vercel as well, and let Vercel pass `/api/*` on to the API (`web/vercel.json`). The phone then talks to one host only. The build uses `VITE_API_URL=same-origin`. The API, the database, the Claude connector, the scheduler and the web app on Render stay as they are.

- **No caching.** Vercel's CDN obeys the origin's cache headers, and the answers are personal. The API now sends `Cache-Control: private, no-store` on every answer.
- **Login limits.** Behind the proxy everybody arrives from Vercel's addresses. The visitor's address from `x-vercel-forwarded-for` is added to the key. A direct caller can invent that header, so a wider limit on the real peer address and the limit per username stay in force.

## Alternatives considered

- **Cloudflare Worker or an own domain on Render:** Render itself sits behind Cloudflare, so a fault or a block there could hit both.
- **Moving the API to another host:** removes Render completely, but needs new secrets, a new connector address and new cron jobs. It is the next step if Render itself fails.

## Consequences

**Good:** no change on Render needed; web app and API share an origin, so an `HttpOnly` session cookie is now possible (see ADR 0003).

**Bad:** one more provider that sees the traffic, including passwords at login. Browser storage belongs to an address, so everybody logs in again and re-adds the app to the Home Screen. Vercel's free plan is for non-commercial use, so a paid product needs another plan.
