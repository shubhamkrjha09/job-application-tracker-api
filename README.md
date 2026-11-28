# Job Application Tracker API

[![CI](https://github.com/shubhamkrjha09/job-application-tracker-api/actions/workflows/ci.yml/badge.svg)](https://github.com/shubhamkrjha09/job-application-tracker-api/actions/workflows/ci.yml)

A deployed FastAPI application for tracking job applications, with JWT authentication, per-user access controls, PostgreSQL migrations, automated tests and CI. Includes documented query benchmarks and connection-pool debugging under load.

**Live API docs:** https://job-application-tracker-api-bh3z.onrender.com/docs
> Free plan: the first request after a while can take 30–60 s while the server wakes up.

## Highlights

- **Auth and access control:** JWT login with Argon2 password hashing. Each user sees only their own applications; another user's application returns 404, so ids are never confirmed.
- **Query performance:** composite indexes cut the paginated list query from **0.50 ms to 0.015 ms** median database execution time on **100k rows** (`EXPLAIN ANALYZE`, local PostgreSQL). Method in [docs/perf.md](docs/perf.md).
- **Debugged under load:** a local load test exposed connection-pool exhaustion; the fix is summarised [below](#debugging-under-load-connection-pool-exhaustion).
- **Tested:** 64 tests against real PostgreSQL (~98% coverage); CI on every pull request.
- **Operable:** one JSON error format with a `request_id`, JSON access logs, and `/health`, which Render uses as its health check.

## Debugging under load: connection-pool exhaustion

**Test setup (local, not the live deployment):** Apple M5 laptop, one uvicorn worker, local PostgreSQL, Locust with 300 simulated users for 60 s (each registers, logs in, creates 20 applications, then browses with 0.5–2 s think time).

- **Before:** 12.6% of requests failed and many hung for 30 s. Every error was `QueuePool limit of size 5 overflow 10 reached`.
- **Cause:** requests held a database connection while doing work that didn't need one: hashing passwords, waiting for a worker thread after authentication, and an open transaction left by `refresh()` until cleanup.
- **Fix:** hash outside the transaction, release the connection right after loading the user, use `INSERT/UPDATE … RETURNING` instead of `refresh()`, end read transactions right after the query, and return 503 + `Retry-After` after a 5 s pool timeout instead of hanging.
- **After (same test):** 0 failures in 17,375 requests, 294 requests/s, list page p95 20 ms.

These are local results. The live Render deployment (free tier, database in another region) has **not** been load-tested and will be slower in absolute terms. Full tables and method: [docs/perf.md](docs/perf.md).

## Architecture

```mermaid
flowchart LR
    C[Client] -->|HTTPS + JWT| R
    subgraph R[Render web service]
        M[Middleware<br/>request ID, JSON logs] --> RT[Routes] --> S[Services] --> P[SQLAlchemy pool]
    end
    P --> DB[(PostgreSQL<br/>Supabase)]
    CI[GitHub Actions CI] -->|green PR merged to main| R
```

Decisions, trade-offs and failure modes: [docs/design.md](docs/design.md) · Performance: [docs/perf.md](docs/perf.md) · Deploy: [docs/deploy-render.md](docs/deploy-render.md)

## Built with

Python 3.13 · FastAPI · PostgreSQL · SQLAlchemy 2 · Alembic · Pydantic · PyJWT · Argon2 · pytest · Locust · Docker · GitHub Actions · Render · Supabase

## Endpoints

| Method | Endpoint | What it does | Auth |
|---|---|---|---|
| POST | `/auth/register` | Create an account | – |
| POST | `/auth/login` | Get a JWT (form: `username` = email, `password`) | – |
| GET | `/auth/me` | Current user | ✓ |
| GET | `/applications` | Your applications, paged: `status`, `company`, `sort`, `limit`, `offset` | ✓ |
| POST | `/applications` | Add one (`company`, `role`, optional `applied_on`, `job_url`, `notes`) | ✓ |
| GET | `/applications/{id}` | Get one | ✓ |
| PATCH | `/applications/{id}` | Update only the fields you send | ✓ |
| DELETE | `/applications/{id}` | Delete one | ✓ |
| GET | `/health` | App + database status (200 or 503) | – |

In `/docs`, click **Authorize** and log in to try the protected endpoints.

Example: `GET /applications?status=Interview&limit=2`

```json
{
  "items": [
    {"id": 7, "company": "Zepto", "role": "Backend Engineer", "status": "Interview",
     "applied_on": "2026-11-20", "job_url": "https://example.com/jobs/123", "notes": null,
     "created_at": "2026-11-20T10:12:00Z", "updated_at": "2026-11-24T09:30:00Z"}
  ],
  "total": 1, "limit": 2, "offset": 0
}
```

Errors always look like `{"error": {"code": "not_found", "message": "Application not found", "request_id": "..."}}`; a 422 also lists each failing field.

## Run it locally

**With Docker (easiest):**

```bash
cp .env.example .env        # set JWT_SECRET to 32+ random characters
docker compose up --build   # API + PostgreSQL; migrations run on startup
```

Open http://localhost:8000/docs.

**Without Docker** (PostgreSQL running, database `jobtracker`):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL="postgresql+psycopg://USER@localhost:5432/jobtracker"
export JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
alembic upgrade head
fastapi dev main.py
```

## Tests and checks

**Run automatically by CI** (GitHub Actions, on every pull request and every push to `main`):

- `ruff` lint and format check
- 64 tests with `pytest` against a real PostgreSQL service; coverage must stay above 90%
- `alembic check`: fails if a model changed without a migration
- Docker image build, then `docker compose up` and a smoke test (register → login → create → list)

```bash
ruff check . && ruff format --check .
pytest --cov=app        # uses database jobtracker_test
```

The test schema is built by the real migrations, and every test runs in a rolled-back transaction.

**Run manually** (not part of CI; use a throwaway database):

```bash
python -m scripts.benchmark_list_query --seed   # index benchmark, EXPLAIN ANALYZE
locust -f loadtest/locustfile.py --host http://127.0.0.1:8000 --headless -u 300 -r 30 -t 60s
```

## Project structure

```
app/
  api/routes/   HTTP layer: auth, applications, health
  api/deps.py   current-user dependency (JWT)
  services/     business rules, no FastAPI imports
  db/           engine, session, SQLAlchemy models
  schemas/      Pydantic request/response models
  core/         settings, security, errors, logging, middleware
migrations/     Alembic migrations 0001–0004
tests/          API, service, auth, paging, error/logging tests
loadtest/       Locust load test (manual)
scripts/        index benchmark (manual)
docs/           design, performance, deploy notes, learning log
```

## Known limitations

- **No rate limiting on `/auth/*`.** Password hashing is deliberately expensive, so a burst of logins is the easiest way to overload the service.
- **No metrics or alerting.** Only JSON logs and `/health`; no request-rate, latency or pool-usage dashboards.
- **Access tokens only.** No refresh tokens, and a token can't be revoked before it expires (30 min).
- **Offset pagination.** Deep pages get slower; keyset pagination would fix that.
- **Company search isn't indexed** (`ILIKE '%…%'`); a `pg_trgm` index would be needed at scale.
- **Free-tier, single-instance hosting.** Render sleeps when idle, Supabase pauses after a week without traffic, and migrations run on startup (fine for one instance, not for several).
- **The live deployment hasn't been load-tested.** The load-test numbers above are from a local run.
- **No delete-account endpoint** yet.

