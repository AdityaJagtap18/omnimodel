# 6. Security Design

## 6.1 Authentication

- **Password storage**: bcrypt via `passlib`, never plaintext, never reversible.
- **Access token**: JWT, `HS256`, short-lived (15 min), payload `{sub: user_id, role, exp, iat}`. Held in
  memory on the frontend (an `AuthService` signal), **not** `localStorage`, to limit XSS blast radius —
  this replaces today's `sessionStorage`-held plain user object, which is strictly weaker (no signature,
  no expiry) than what Phase 2 introduces.
- **Refresh token**: opaque random token, long-lived (7 days), stored httpOnly + `Secure` + `SameSite=Lax`
  cookie, and server-side in a `refresh_tokens` table (hashed) so a logout or admin-forced revoke can
  invalidate it before expiry. Rotated on every use (old one invalidated, new one issued) to limit replay
  if one leaks.
- `AuthService.login()`'s internals change to call the real endpoint and store the returned access token
  in a signal; its **public shape — `login()`, `logout()`, `isAuthenticated`, `role`, `currentUser$`** —
  does not change, so `authGuard`/`adminGuard` and every template reading `auth.role()` need no edits
  (per §1.5 of the audit).
- `HttpClient` interceptor (new, additive) attaches `Authorization: Bearer <token>` to every request and
  on a `401` attempts one silent refresh before failing the original request through to the calling
  service's error path.

## 6.2 Credentialed CORS

The refresh cookie only reaches the API if the browser is allowed to send credentials cross-origin
(frontend on `:4200`/served by nginx, API on `:8000`, different origins in dev and plausibly in prod too).

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,        # exact origins from config, never "*"
    allow_credentials=True,                      # required for the browser to send/receive the refresh cookie
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)
```

`allow_credentials=True` combined with a wildcard origin is both insecure and rejected by browsers
outright, which is why `allow_origins` is always an explicit list (one dev origin, one prod origin),
sourced from `Settings`/env, never computed or wildcarded.

## 6.3 CSRF protection

A JWT sent via `Authorization` header is not CSRF-exposed (a cross-site form post can't set a custom
header), but the **httpOnly refresh cookie** is a cookie, and cookies are attached by the browser
automatically — so `POST /auth/refresh` and `POST /auth/logout` (the only two endpoints that rely on the
cookie alone) need their own CSRF defense:

- **Double-submit cookie pattern**: on login, the server also sets a second, *non-httpOnly* cookie
  (`csrf_token`, `SameSite=Lax`) containing a random value. The frontend's `HttpClient` interceptor reads
  this cookie and echoes it back as an `X-CSRF-Token` header on every state-changing request
  (`POST`/`PUT`/`DELETE`). The server rejects the request (`403`) if the header is missing or doesn't
  match the cookie. A page on another origin can't read the `csrf_token` cookie's value (cookies aren't
  readable cross-origin via JS) to forge the header, even though the cookie itself would be sent
  automatically.
- `SameSite=Lax` on both cookies is a second, independent layer — it already blocks the cookie from
  being attached to most cross-site `POST`s (form submissions, fetches from another origin), so the
  double-submit header is defense-in-depth rather than the sole protection.
- Endpoints that only use the `Authorization: Bearer` header (everything except `/auth/refresh` and
  `/auth/logout`) do not need the CSRF header — there's nothing for a forged cross-site request to ride
  on, since the browser won't attach an `Authorization` header set by JS on another origin's page.

## 6.4 Refresh-token rotation and reuse detection

> **Revision note (post-review):** the previous version of this section relied on a flat 5-second
> "grace window" during which an already-rotated token was still silently accepted, with no stated model
> for *why* that was safe or how it told legitimate concurrency apart from an attacker replaying a
> captured cookie. That was a real gap — a fixed time window is not a security model, it's a guess. This
> revision replaces the time-based grace window with a **lock-and-cache** design: concurrency is handled
> by serializing concurrent requests for the *same* token through a row lock and returning the identical
> already-issued result to any request that was genuinely racing, while reuse detection is based on
> **whether a token was already consumed by a completed rotation**, not on elapsed time.

**Schema** (unchanged from the prior draft): `refresh_tokens` table —
`{id, user_id, token_hash, family_id, created_at, expires_at, revoked_at, replaced_by_id,
rotation_response_cache JSONB, rotation_response_expires_at}`. `family_id` is shared by every token
descended from one original login — rotation creates a new row with the same `family_id`, not a new
family. The two new columns hold the cached result of a rotation, explained below.

**6.4.1 — The core problem this has to solve.** A refresh token is meant to be single-use. But a browser
can legitimately send **two or more concurrent `POST /auth/refresh` requests carrying the exact same
cookie value** — not because of an attack, but because the refresh cookie is shared storage across every
tab of the same browser profile: if two tabs independently notice an expiring access token at nearly the
same moment (or the interceptor's silent-refresh-on-401 fires from two simultaneous API calls in one
tab), both requests present the same, still-valid, not-yet-rotated token. Whichever one the server
processes first will rotate it; the second, arriving microseconds later, must not be treated as an
attacker replaying a stolen token — but a third request, arriving an hour later with that same
now-long-rotated token, almost certainly should be.

**6.4.2 — Serializing concurrent rotation with a row lock.** `POST /auth/refresh` begins its transaction
with `SELECT ... FOR UPDATE` on the presented token's row (locked by `token_hash`, found via its
`family_id` scope). If a second request for the same token arrives while the first still holds the lock,
it blocks — genuinely waits — rather than racing to also read "not yet revoked" and also attempt a
rotation. This is what actually prevents two rotations from both succeeding for one token; it is a
database concurrency primitive, not a timing assumption.

**6.4.3 — The idempotent rotation-response cache (legitimate concurrency).** The request that wins the
lock performs the rotation as before (issue new access + refresh token, same `family_id`; mark the
presented row `revoked_at = now()`, `replaced_by_id = <new row>`) and additionally writes its exact
response payload into that row's `rotation_response_cache`, with `rotation_response_expires_at` set a
short, fixed duration ahead (e.g. 10 seconds — chosen generously relative to realistic network/DB
latency for a request that was already in flight when the lock was acquired, not as an independent
security boundary by itself; see §6.4.4 for why it doesn't need to be). When the blocked second request
obtains the lock next, it sees `revoked_at` already set — but **also** sees a non-expired
`rotation_response_cache` on that same row, and returns that cached payload verbatim (the same new
access + refresh token pair) instead of treating this as reuse. This is the mechanism that replaces the
old flat grace window: it only ever activates for a request that was *already holding the lock queue*
for *this specific rotation event*, not for any request presenting an old token at some arbitrary later
time, which is the actual distinction between "legitimate concurrency" and "reuse" that the review asked
for.

**6.4.4 — Why this is safe even though a short cache window still exists.** The cache only returns a
token pair that the legitimate rotation already generated and already sent to the first requester — it
never mints a second, independent token pair. So even in the worst case (an attacker's replayed request
happens to land inside the few-second cache window), the outcome is identical to the attacker simply
having a copy of a token the legitimate client also already received in that same instant — no
additional secret is disclosed and no additional session is created beyond the one rotation that was
always going to happen. This is a materially different, and weaker, failure mode than the original
design's flat window, which would have silently accepted the *stale pre-rotation* token as if it were
still live. Once `rotation_response_cache` expires, the row offers nothing further: a token presented
after that point with `revoked_at` already set and no live cache entry is unambiguous reuse.

**6.4.5 — Reuse detection and session revocation.** On `POST /auth/refresh`, after the lock/cache check
above:
1. **Token found, not revoked, not expired** → normal rotation (§6.4.3's winning path).
2. **Token found, `revoked_at` set, live `rotation_response_cache`** → legitimate concurrency; return the
   cached response (§6.4.3).
3. **Token found, `revoked_at` set, no live cache (expired or never existed)** → **unambiguous reuse.**
   Revoke the **entire token family** (every row sharing `family_id`, including the current, otherwise
   still-valid, latest token in that chain) and respond `401`. The user — and anyone else holding a
   token from that family, legitimate or not — is forced to re-login. This is the intended outcome: a
   token that was already consumed by a completed rotation has no legitimate reason to resurface later.
4. **Token not found at all** → `401`, no family to revoke (unknown/garbage token presented).

**6.4.6 — Multiple browser tabs, restated precisely.** Because the refresh cookie is per-browser-profile,
not per-tab, "concurrent refresh from multiple tabs" is exactly the §6.4.1–6.4.3 scenario and is handled
by it: every tab ends up with a valid, matching access token after the race resolves, with exactly one
rotation having actually occurred. No tab-coordination logic is needed on the frontend — each tab's
`AuthService` just calls `POST /auth/refresh` when it independently decides to, and the backend's
lock+cache design makes the outcome correct regardless of how many tabs did so at once. The frontend
does **not** need its own cross-tab mutex (e.g. via `BroadcastChannel` or `localStorage` locking) for
correctness — that would be solving the same problem twice — though it remains a reasonable *efficiency*
optimization to consider later (avoiding redundant refresh calls), not a correctness requirement.

**6.4.7 — What stays true from the prior draft:** every refresh token is still effectively single-use
(rotation still happens exactly once per token, enforced by the row lock rather than hoped for); the
family-revoke-on-reuse rule still makes a stolen refresh cookie a self-limiting event, for the same
reason as before — the legitimate user's next normal refresh after a theft will, with overwhelming
probability, fall into case 3 above (no live cache, since the attacker's use and the legitimate use are
not the same in-flight request) and revoke the whole family, forcing re-login for both parties. What
changed is that this guarantee is now tied to an actual concurrency-control mechanism instead of an
unexplained timing assumption.

## 6.5 Logout and token revocation

- `POST /auth/logout`: revokes the **entire current token family** (not just the presented token) —
  logout is "end this session everywhere it was rotated to," not just "stop the current tab." Clears
  both the refresh and CSRF cookies in the response.
- `POST /auth/logout` does **not** need (and does not accept) a request body; the acting token/cookie
  identifies what to revoke.
- A short-lived access token (15 min, §6.1) is never individually revocable (JWTs are stateless by
  design) — this is accepted as the standard trade-off: the blast radius of a leaked access token is
  capped at 15 minutes by expiry alone, and the refresh-token family is what's actually revoked for any
  "kill this session now" action (logout, forced revoke, deactivation below).
- **Admin-forced revoke**: a new admin-only action, `POST /users/{id}/revoke-sessions`, revokes every
  refresh-token family belonging to that user — used together with account deactivation.

## 6.6 Session restoration after browser refresh

On app bootstrap (before the router activates any guarded route), `AuthService` makes exactly **one**
silent attempt: `POST /auth/refresh` using whatever refresh cookie the browser already holds (no access
token needed to attempt this — the cookie is enough). Three outcomes:

- **Succeeds** → `AuthService` has a fresh access token and calls `GET /auth/me` to populate
  `currentUser$`/`role`, exactly reproducing today's `restore()` method's job (which currently just reads
  `sessionStorage` synchronously) — the only visible difference is this is now one network round-trip
  instead of a synchronous read, so `app.routes.ts`'s guards are unaffected but the app's bootstrap flow
  briefly shows a loading state (a new, small `AppInitializer`/`APP_INITIALIZER`-equivalent gate on the
  router, not a new screen) rather than flashing the login page then redirecting.
- **Fails (no cookie, expired, or revoked)** → treated as logged-out; `authGuard` redirects to `/login`
  exactly as it does today for "no session."
- This is a **one-shot check on load**, never a background poll — matching §10 of the integration matrix
  ("`AuthService` does not poll").

## 6.7 Account deactivation and role-change handling

- `PUT /users/{id}` (new, admin-only, backs a "Deactivate" action the Users screen's existing invite/
  remove pattern is extended with — additive, not a redesign) sets `status = "deactivated"` and calls the
  same session-revocation path as §6.5's admin-forced revoke.
- `get_current_user` checks `status == "active"` on **every** request (not just at login) — a
  deactivated user's still-valid 15-minute access token stops working on its very next request after
  deactivation, not just after it naturally expires, because the check re-reads the user row rather than
  trusting the JWT payload alone for anything beyond identity/role hints.
- **Role change**: changing `users.role` similarly takes effect on the next request, for the same
  reason — the JWT's embedded `role` claim is treated as a *cache*, re-validated against the DB row on
  every request for admin-gated endpoints specifically (`require_admin` re-reads `user.role` from the DB
  via `get_current_user`, it does not trust the token's `role` claim in isolation). This trades a small
  amount of per-request DB lookup cost for the property that a demoted admin can't keep using admin
  endpoints for up to 15 minutes on a stale token.
- Both actions write an `audit_log` row (§3.7) with before/after role or status.

## 6.8 Authorization (RBAC)

Two roles today, matching `UserRole` (`admin | user`) exactly — no new role is introduced:

| Role | Can reach |
|---|---|
| `user` | `/app/*` routes and their endpoints: chat, documents, compare (base vs. a *deployed* trained model only — a non-admin cannot compare against an undeployed experiment's checkpoint) |
| `admin` | everything a `user` can, plus all `/admin/*` endpoints: datasets, fine-tuning, experiments, model registry, observability, deployments, users, settings |

Enforced with two FastAPI dependencies, mirroring the two existing frontend guards 1:1:

```python
def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User: ...
def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, detail="Admin role required", ...)
    return user
```

Every route handler in `api/v1/*.py` that is "admin only" in the integration matrix depends on
`require_admin`; every other authenticated route depends on `get_current_user`. This is checked **on the
server**, independent of the frontend's `adminGuard` — the frontend guard is a UX convenience (don't even
render the admin shell for a `user` role), not the security boundary.

## 6.9 Ownership rules

`conversations`, `messages`, and `documents` are scoped to `created_by`/`owner_id`. Every read/write
endpoint for these filters `WHERE owner_id = current_user.id` — a `user` can never fetch another user's
conversation or document by guessing an id (`404`, not `403`, returned for someone else's resource, to
avoid confirming the id exists).

## 6.10 Secrets

- `JWT_SECRET`, `DATABASE_URL`, `REDIS_URL`, `MLFLOW_TRACKING_URI` are environment variables, loaded via
  Pydantic `Settings`, never hardcoded or committed. `.env.example` is committed with placeholder values;
  `.env` is `.gitignore`d.
- Hugging Face tokens (for gated models, if ever needed) follow the same pattern — a `HF_TOKEN` env var
  read only inside the `gpu` worker, never exposed to the API container or the frontend.
- No secret is ever included in an API response body or in MLflow-logged params.

## 6.11 Input validation and abuse limits

- Every request body is a Pydantic model — unknown fields rejected (`model_config = {"extra": "forbid"}`),
  so a malformed request fails fast with a clear `422` rather than silently dropping fields.
- File uploads: size-capped (configurable, default 25MB for documents, 500MB for datasets) and
  extension/MIME-checked before being handed to a parser.
- Basic per-user rate limiting on `POST /conversations/{id}/messages` and `POST /comparisons` (a simple
  Redis counter, e.g. 30/min) so a buggy frontend retry loop can't flood the GPU queue.
- CORS restricted to the known frontend origin(s) from `Settings`, not `*`.
