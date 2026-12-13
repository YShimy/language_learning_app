# ADR 0001: Connector hosting and authentication

- **Status:** Proposed (fill in after Spike 01)
- **Date:** YYYY-MM-DD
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
- Result:
- Evidence (what Claude showed, `booted_at` value):

**Q2. Can I keep strangers out without a full OAuth server?**
- Did the API key / request headers option appear in my Claude account? yes / no
- Unauthenticated `curl` → status:
- Wrong key → status:
- Right key → status:

**Q3. What happens on a cold start?**
- My prediction before testing (a / b / c) and why:

| Run | Date/time | Idle min | What Claude showed | Rough seconds | `uptime_seconds` |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |

- Raw cold start with `time curl …/healthz`:
- Was my prediction right? What did I learn?

**Render account:** card required at sign-up / for the free instance? yes / no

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

<!-- One paragraph: what we chose and the main reason, tied to the measurements. -->

## Consequences

<!-- What gets easier, what gets harder, what we now have to build or watch.
     Include what would make us revisit this decision. -->
