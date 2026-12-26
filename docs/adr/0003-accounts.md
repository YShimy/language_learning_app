# ADR 0003: Accounts: one shared course, personal progress, opaque sessions

- **Status:** Accepted
- **Date:** 2026-12-26
- **Deciders:** Youssef

## Context

The app was built for one person: progress sat in the same rows as the course, and one static key opened everything. Friends and family should be able to sign up and learn from lesson 1 with their own progress, without touching the owner's. Constraints: free hosting with 512 MB of memory, no email service, a public repository, a Claude connector that must stay the owner's, and web app and API on two different sites (`onrender.com` subdomains are separate sites to a browser).

## Decision

- **Split shared from personal data.** Lessons, their words, chapters, exercises, missions and dialogues are shared. `words` is each user's own copy (learning a lesson already copied its words), and what used to sit on shared rows moved to `*_progress` tables. Every personal table has a `user_id` with `ON DELETE CASCADE`.
- **`user_id` is a required argument** of every query function and has no default in the database, so forgetting it is an error and not a leak. A test populates every personal table for one user and then reads and writes as another.
- **Opaque session tokens** sent as `Authorization: Bearer`, stored as SHA-256. Remembered: 90 days, extended by use. Not remembered: 12 hours.
- **Argon2id** (19 MiB, 2 passes) from `cryptography`, which push notifications already need. At most two hashes at a time, because of the memory limit.
- **The static keys stay**, and act for the owner: the connector, the scheduler and phones from before accounts keep working. `API_KEY` is also how the owner sets their first password, so no password or hash is ever in the repository.
- **Open sign-up**, limited by throttles, a cap on users, and a switch in the admin screen.

## Alternatives considered

### JWTs instead of stored sessions
No database read per request, but logging out or resetting a password could not end a session before it expires without a list of revoked tokens, which is a session table again. One indexed read per request is cheap here.

### A cookie instead of `localStorage`
An `HttpOnly` cookie can't be read by injected scripts. But web app and API are on different sites, and Safari blocks third-party cookies, so logins would not survive on an iPhone. With an own domain (`app.` and `api.` under it) this should be revisited. Until then the app never uses `innerHTML`, so there is no known way to inject a script.

### Copying the course for each user
Simple queries, but a corrected word or a new lesson would reach only new users, and storage would grow with every sign-up.

### An auth provider (Auth0, Clerk, Supabase)
Less code to get wrong, but another account to run, and most need email or a social login. For at most 100 users who know each other, a username and a password reset by the admin is enough.

## Consequences

**Good:** the owner's data moved without visible change; new users cost a few rows; a leaked database holds no usable token; sessions can be ended at once.

**Bad:** a user's `words` are copies, so a corrected word reaches only people who learn the lesson later; people who already learned it are offered new words, not corrections. No self-service password reset. Throttles live in memory, so they reset on a deploy and would need a shared store with several instances. Isolation depends on application code and its tests; Postgres row-level security would be a second lock.

**Risks:** open sign-up on a free host can be flooded. The signals are many new names in the admin screen or `429` responses in the logs; the answer is closing sign-up there.
