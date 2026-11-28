# Learning log

## Step 1 — Restructure into an `app/` package
- **What:** split the single `main.py` into `core/` (settings), `db/` (engine, session, tables), `schemas/` (Pydantic models), `services/` (business logic) and `api/routes/` (HTTP layer). Root `main.py` now only re-exports `app`, so the Render start command `uvicorn main:app` still works.
- **Why:** routes only translate HTTP ↔ Python; services hold the logic and have no FastAPI imports, so they can be unit-tested and reused. Settings come from env vars via pydantic-settings instead of a hard-coded URL.
- **Watch out:** behaviour is unchanged on purpose (same paths, status codes, 404/422). `create_all` on startup is still there; it goes away when Alembic is added.

## Step 2a — Alembic migrations
- **What:** added Alembic. `migrations/env.py` reads the URL from the app settings and the tables from `Base.metadata`. Revision `0001` creates the `applications` table exactly as it already exists. Removed `create_all` from app startup.
- **Why:** `create_all` only creates missing tables; it can never add a column to an existing one. Any model change would silently break the live database. Migrations are versioned, reviewable, and can be rolled back (`alembic downgrade -1`).
- **Existing databases (local + Render):** the table is already there, so mark it once with `alembic stamp 0001`, then always run `alembic upgrade head` before starting the app.
- **Bug I hit:** `requirements.txt` had no newline at the end, so appending a package glued it onto the previous line (`psycopg[binary]==3.3.6pydantic-settings==2.15.0`). Fixed; always end files with a newline.

## Step 2b — Richer data model
- **What:** `status` is now a Python `Enum` stored as VARCHAR + CHECK constraint; added `applied_on` (defaults to today), `job_url` (validated URL), `notes`, `created_at`, `updated_at`. Migration `0002` changes the table without losing data. PATCH now updates only the fields you send (`model_dump(exclude_unset=True)`), and an empty PATCH is a 422.
- **Why VARCHAR + CHECK, not a native Postgres ENUM:** adding a value to a native ENUM needs `ALTER TYPE`, which is awkward inside migrations; a CHECK constraint is one line to change. Bad statuses are still rejected by the database, not just by Pydantic.
- **Why server defaults for timestamps:** the database sets them, so they are correct even for rows written outside the API, and old rows got values when the column was added.
- **How I tested the migration:** a DB at 0001 with an existing row → `upgrade head` → row kept and got dates → `alembic check` shows no drift → `downgrade -1` and back up → also built a fresh DB from zero. 8 tests pass.
- **Interview question to expect:** "Why not let `create_all` handle it?" → it never alters existing tables, so the new columns would never reach production.

## Step 4 — Test foundation
- **What:** the test DB schema is built once per run by `alembic upgrade head` (not `create_all`), and each test gets a session inside a transaction that is rolled back at the end (`join_transaction_mode="create_savepoint"`, so the app's own `commit()` calls stay inside it). `get_db` is overridden to use that session. Tests split into API tests and service unit tests. 1 → 25 tests, 97% coverage (`pytest --cov=app`).
- **Why migrations in tests:** if a migration is broken, the tests fail before it ever reaches production.
- **Why rollback per test:** faster than dropping tables each time, and no test depends on another's data (`test_list_is_empty_at_start` proves it).
- **Worth saying in an interview:** I test the database CHECK constraint directly, because Pydantic only protects the API path; the database protects every path.

## Step 5 — JWT auth and per-user data
- **What:** `users` table; `/auth/register` (201, 409 on duplicate email), `/auth/login` (OAuth2 password form → JWT, 30 min), `/auth/me`. Passwords hashed with Argon2 (pwdlib). Every `/applications` route needs a token, and every query filters by `user_id`. Migration `0003` adds `users` and a NOT NULL `user_id` foreign key with an index. 25 → 40 tests, 98% coverage.
- **Decisions to explain:**
  - Another user's application returns **404, not 403**, so an attacker can't learn which ids exist.
  - Login with an unknown email still runs a hash check against a dummy hash, so response time doesn't reveal which emails are registered.
  - Emails are stored lower-case, so `Alice@x.com` and `alice@x.com` are the same account.
  - `JWT_SECRET` must be 32+ characters (HS256 key length); the app refuses to start otherwise. PyJWT's warning in the tests is how I found this.
  - Old rows had no owner (the API used to be public), so `0003` deletes them before making `user_id` NOT NULL. Fine for demo data; with real users I'd assign them to an account instead.
- **Tests that prove it:** expired token, token signed with another secret, garbage token → 401; Bob can't read, update or delete Alice's application (404) and her row is unchanged.
- **Interview questions to expect:** "Where would you store the token in a browser?", "How would you add refresh tokens?", "Why not sessions?" (stateless API, easy to scale behind a load balancer; trade-off: can't revoke a JWT before it expires without a denylist).

## Step 6 — Pagination, filters, sorting and indexes
- **What:** `GET /applications` returns `{items, total, limit, offset}` with `status`, `company` search, `sort` and `limit`/`offset` (limit capped at 100). Migration `0004` adds `(user_id, created_at, id)` and `(user_id, status, created_at, id)` indexes, and drops a duplicate primary-key index plus the now-redundant `user_id` index. 40 → 51 tests.
- **Measured, not guessed:** `scripts/benchmark_list_query.py` seeds 100k rows and runs `EXPLAIN ANALYZE` 50× per query. Default page 0.496 → 0.015 ms (~33×); status filter 0.327 → 0.014 ms; count 0.282 → 0.023 ms (index-only scan). See `docs/perf.md`.
- **Why `id` is in the sort and the index:** many rows can share the same `created_at`; without a tie-breaker the order between pages isn't guaranteed and a row can appear twice or be skipped.
- **Why limit ≤ 100:** one request can't ask the database for a million rows.
- **Trade-off I'd mention:** offset pagination is simple but deep pages get slower (`OFFSET 100000` still walks those rows). Keyset pagination (`WHERE (created_at, id) < (:last_created_at, :last_id)`) fixes that; not needed at this size.
- **Not indexed on purpose:** `company ILIKE '%x%'` can't use a B-tree index. If search got slow I'd add a `pg_trgm` GIN index.

## Step 7 — Errors, request IDs, JSON logs, health check
- **What:** every error returns `{"error": {code, message, request_id[, details]}}`; middleware gives each request an id (`X-Request-ID`, kept from the caller if it's safe, else generated), logs one JSON line per request with status and `duration_ms`, and turns any unhandled exception into a clean 500. `GET /health` runs `SELECT 1` and returns 503 if the database is down. 51 → 62 tests.
- **Why request IDs:** a user reports "it failed", gives the id from the error, and one search in the logs shows exactly that request, including the stack trace.
- **Why JSON logs:** log tools (CloudWatch, Loki, Datadog) can filter by field, e.g. all requests with `status >= 500` or `duration_ms > 500`.
- **Why validate the incoming id:** it ends up in logs; a header with a newline could fake extra log lines (log injection).
- **Bug I found:** Alembic's `fileConfig` disables every logger that already exists, so after migrations ran in the tests, our access logger went silent. Fixed with `disable_existing_loggers=False`.
- **Health vs. readiness (interview):** this is a combined check. In Kubernetes you'd often split liveness (process alive, no DB) from readiness (can serve traffic, DB ok), so a DB outage doesn't restart every pod.

## Step 8 — Docker
- **What:** `Dockerfile` (python:3.13-slim, dependencies installed in their own cached layer, runs as non-root `appuser`, HEALTHCHECK on `/health`, start command runs `alembic upgrade head` then `exec uvicorn`). `docker-compose.yml` runs the API with PostgreSQL 16; the API waits for the database's healthcheck; data in a named volume. `.dockerignore` keeps tests, docs, `.env` and `.git` out of the image.
- **Decisions to explain:**
  - **Non-root user:** if the app is ever exploited, the attacker isn't root inside the container.
  - **Requirements copied before the code:** changing a `.py` file doesn't reinstall every package, so rebuilds take seconds.
  - **`exec uvicorn`:** uvicorn becomes PID 1 and gets the stop signal, so `docker stop` shuts it down cleanly instead of being killed after 10 s.
  - **Postgres port not published:** only the API container can reach the database.
  - **`JWT_SECRET` is required** (`${JWT_SECRET:?...}`): Compose refuses to start without it, no insecure default sneaks into a deployment.
  - **Migrations on startup:** simple and fine for one instance. With several replicas I'd run migrations once as a separate release/job step so two containers don't race.
- **How I verified without Docker on my laptop:** copied only the files the image contains into a clean folder, ran the exact start command against a brand-new empty database: all 4 migrations ran, then health, register, login, create and list worked, and the HEALTHCHECK command exited 0. The real `docker build` + `docker compose up` runs in CI (Step 9).

## Step 9 — GitHub Actions CI
- **What:** `.github/workflows/ci.yml` with two jobs. **test:** ruff lint + format check, 62 tests against a real PostgreSQL service container, coverage gate (≥ 90%, currently ~98%), `alembic check` (fails if someone changes a model without a migration). **docker** (runs only if tests pass): `docker compose up --build`, waits for `/health`, smoke-tests register → login → create → list with curl + jq, checks the container isn't running as root, prints logs on failure, always tears down.
- **Lint fixes it found:** `raise ... from None` inside `except` (cleaner tracebacks), `enum.StrEnum` instead of `str, Enum`, long lines. Applied `ruff format` once so style is never discussed in review again.
- **Why real Postgres in CI, not SQLite:** the CHECK constraint, `ILIKE`, index behaviour and migrations are Postgres-specific; SQLite would pass tests that fail in production.
- **Why `concurrency: cancel-in-progress`:** pushing twice quickly cancels the older run instead of wasting minutes.
- **Why a smoke test after the build:** unit tests prove the code; the smoke test proves the *image* starts, migrates an empty database and serves real requests.

## Step 10a — Make the live database upgradeable
- **Problem:** the live Render DB was created by `create_all`, so it has the `applications` table but no Alembic history. `alembic upgrade head` would fail on `0001` ("table already exists"). The usual fix is a manual `alembic stamp 0001` against production, which means handling the production DB URL by hand.
- **Fix:** `0001` checks `has_table("applications")` and adopts the existing table. Tested by building the schema with the *original app's own code* from `main`, adding a row, then `upgrade head`: all four migrations ran, `alembic check` showed no drift, and a second run was a no-op.
- **Deploy settings** are in `docs/deploy-render.md`.

## Step 11 — Load test, and the bug it found
- **What:** a Locust test (`loadtest/locustfile.py`) that behaves like real users. 50 users: fine (p95 29 ms). 300 users: 12.6% of requests failed and many hung 30 s.
- **How I debugged it:** grouped the server's JSON logs by exception: all 79 were `QueuePool limit ... timeout 30.00`. Then compared server-side `duration_ms` with client latency: the time was spent *inside* the app waiting for a connection, not in queries (they take ~1 ms). Measured Argon2 alone (24 ms; 40 in parallel < 1 s) to rule out "hashing is just slow".
- **Root cause:** requests held a DB connection while doing things that don't need one: password hashing, waiting for a worker thread between the auth dependency and the route, and an open transaction left by `refresh()` until cleanup ran. 15 connections vs 40 threads: under a burst, all connections end up parked.
- **Fix:** hash outside the transaction, release the connection after loading the user, `expire_on_commit=False` + `eager_defaults` (RETURNING instead of a second SELECT), end read transactions right after the query, 5 s pool timeout → 503 + Retry-After.
- **Result:** 0 failures in 17,375 requests, 9.6 → 294 req/s, list p95 20 ms (`docs/perf.md`).
- **Interview story (STAR):** this is the best one in the project — a real production-style bug found by measuring, debugged from logs, fixed at the root, and verified with the same test.
- **Lesson:** a connection pool is a shared, tiny resource. Hold a connection only while a query is running.

## Step 12 — README and design doc
- **What:** rewrote the README for a reader who has 2 minutes: what it is, highlights with real numbers, an architecture diagram (Mermaid, renders on GitHub), endpoints, how to run, how it's tested, and my "mistakes" stories. Added `docs/design.md`: scope, architecture, data model (ER diagram), a decisions/trade-offs table, failure modes, testing/delivery, and what I'd do next.
- **Why a design doc:** it's what a team reviews *before* code. In interviews it gives me a script for "walk me through your project": problem → architecture → three trade-offs → one hard bug → what's next.
- **Practise out loud:** pick any row of the trade-offs table and explain the alternative and why I didn't choose it.
