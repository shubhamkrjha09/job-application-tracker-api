# Job Application Tracker API

[![CI](https://github.com/shubhamkrjha09/job-application-tracker-api/actions/workflows/ci.yml/badge.svg)](https://github.com/shubhamkrjha09/job-application-tracker-api/actions/workflows/ci.yml)

A REST API for tracking job applications: each user signs up, records where they applied, moves applications through `Applied → Interview → Offer / Rejected`, and finds them again by status, company or date. I built it to track my own applications, then took it from a basic CRUD app to a production-style service: migrations, auth, indexes, structured logging, Docker, CI, load testing and a live deployment.

**Live API docs:** https://job-application-tracker-api-bh3z.onrender.com/docs
> Free plan: the first request after a while can take 30–60 s while the server wakes up.

## Highlights

- **JWT auth with per-user data:** Argon2 password hashing; another user's application returns 404, so ids are never confirmed.
- **Indexed paging and filtering:** composite indexes cut the list query from **0.50 ms to 0.015 ms on 100k rows** (`EXPLAIN ANALYZE`).
- **Load-tested:** Locust at 300 concurrent users found a connection-pool exhaustion bug; after the fix, **0 failures in 17,375 requests and 294 req/s** on one worker (was 12.6% failing).
- **Operable:** one JSON error format with a `request_id`, JSON access logs, `/health` used by Render's health check.
- **Safe changes:** Alembic migrations run on every deploy; **64 tests (~98% coverage)** against real PostgreSQL; CI lints, tests, checks migrations and smoke-tests the Docker image on every PR.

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

```bash
ruff check . && ruff format --check .
pytest --cov=app                              # 64 tests, uses database jobtracker_test
python -m scripts.benchmark_list_query --seed # index benchmark (use a throwaway DB)
locust -f loadtest/locustfile.py --host http://127.0.0.1:8000 --headless -u 300 -r 30 -t 60s
```

The test schema is built by the real migrations, and every test runs in a rolled-back transaction. CI runs all of this on every pull request, plus a Docker build and smoke test.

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
loadtest/       Locust load test
scripts/        index benchmark
docs/           design, performance, deploy notes, learning log
```

## Mistakes I made along the way

**Three applications with the same id**
In my first POST endpoint, I let the user send the id. In Swagger the id field was 0 by default, and I clicked Execute a few times without changing it. Three applications ended up with id 0, and when I called GET /applications/0, I only ever got the first one. The others were basically lost. That's when I understood that the user shouldn't decide the id at all. I made a separate model with only company and role, and let the server set the id and the "Applied" status.

**Ids repeating after a delete**
After that, I used len(applications) + 1 for the next id. It looked fine until I deleted an application from the middle. The list got shorter, so the next new application got an id that already existed. I only noticed because I tested the steps one by one: add, add, delete, add. I changed it to "biggest id + 1", and later PostgreSQL took care of this completely with auto-increment.

**My update worked for id 1 but not id 2**
This one confused me for a while. Updating application 1 worked, but application 2 kept giving 404 even though it existed. The problem was one indentation level: my "not found" error was inside the for loop, so the loop stopped after checking just the first item. Now when I search through a list, I always check that the "not found" part comes after the loop, not inside it.

**Getting 500 instead of 422**
I added a rule that the company name can't be empty, but I put it on the wrong Pydantic model. So an empty company didn't get rejected at the start. It went into my code and crashed it, and the API returned 500. Moving the rule to the request model fixed it, and now the user gets a 422 that tells them what's wrong. It made me realise a 500 means my code broke, while a 422 means the user sent bad data, and the user should never see the first one for something like this.

**Everything disappeared on restart**
For a long time my data was just a Python list, so every time I saved a file and the server reloaded, all my test applications were gone. Moving to PostgreSQL with SQLAlchemy was the hardest part of the project for me, but it was worth it. The first time I stopped the server, started it again, and my data was still there felt really good.

**The load test that broke it** *(later, after the upgrade)*
At 300 concurrent users, 12.6% of requests failed and many hung for 30 seconds. The logs all said the database connection pool was exhausted. Queries themselves took about 1 ms, so the problem wasn't the database: requests were *holding* connections while doing slow things that didn't need one, like hashing passwords or waiting for a free thread. After fixing it, the same test had 0 failures and 30× the throughput. Lesson: hold a connection only while a query is running. Full story in [docs/perf.md](docs/perf.md).

**My logs went silent in the tests**
Alembic's logging setup switches off every logger that already exists, so once the tests ran the migrations, my access log stopped writing. I only caught it because a test checked the log line. One flag (`disable_existing_loggers=False`) fixed it.

## What I'd add next

Rate limiting on `/auth/*`, refresh tokens, keyset pagination, a `pg_trgm` index for company search, metrics (request rate, p95, pool usage), and a delete-account endpoint. Reasons in [docs/design.md](docs/design.md#7-what-id-do-next).
