# Design notes

A short design doc: what the service does, how it's built, and why each main decision was made.

## 1. Problem and scope

Job seekers apply to dozens of companies and lose track of where each application stands. The API lets a user record applications, move them through `Applied → Interview → Offer / Rejected`, and find them again by status, company or date.

**In scope:** accounts, per-user data, CRUD, paging/filtering/sorting, a production-style deployment.
**Out of scope (for now):** a frontend, email reminders, sharing between users, admin tools.

## 2. Architecture

```mermaid
flowchart LR
    C[Client<br/>Swagger UI / curl] -->|HTTPS + JWT| R

    subgraph R[Render web service - 1 uvicorn worker]
        M[Middleware<br/>request ID · JSON access log · 500 guard] --> RT[Routes<br/>auth · applications · health]
        RT --> S[Services<br/>business rules, no HTTP]
        S --> P[SQLAlchemy session<br/>pool 5 + 10, 5 s timeout]
    end

    P -->|psycopg| DB[(PostgreSQL<br/>Supabase)]
    GH[GitHub main] -->|auto-deploy:<br/>alembic upgrade head, then uvicorn| R
    CI[GitHub Actions<br/>lint · 64 tests · alembic check · Docker smoke test] -->|required green before merge| GH
```

**Layers:** routes translate HTTP ↔ Python and enforce auth; services hold the rules and never import FastAPI (easy to unit-test); the database layer owns the engine, sessions and models. Settings come only from environment variables.

## 3. Data model

```mermaid
erDiagram
    users ||--o{ applications : owns
    users {
        int id PK
        varchar email UK "stored lower-case"
        varchar hashed_password "Argon2"
        timestamptz created_at
    }
    applications {
        int id PK
        int user_id FK "ON DELETE CASCADE"
        varchar company
        varchar role
        varchar status "CHECK in (Applied, Interview, Offer, Rejected)"
        date applied_on "default today"
        varchar job_url
        text notes
        timestamptz created_at
        timestamptz updated_at
    }
```

Indexes: `(user_id, created_at, id)` and `(user_id, status, created_at, id)`, matching the two list queries. Schema changes go through Alembic migrations `0001`–`0004`.

## 4. Key decisions and trade-offs

| Decision | Chosen | Alternative | Why |
|---|---|---|---|
| Auth | Stateless JWT (30 min), Argon2 passwords | Server sessions | No session store; any instance can verify a token. Trade-off: a token can't be revoked before it expires without a denylist. |
| Other users' data | 404 | 403 | 403 would confirm the id exists. |
| Status | VARCHAR + CHECK | Native Postgres ENUM | Adding a status is a one-line migration; the database still rejects bad values. |
| Paging | `limit`/`offset`, `limit ≤ 100`, `id` tie-breaker | Keyset (cursor) | Simple and enough at this size. Deep offsets get slower; keyset is the upgrade path. |
| List performance | Composite indexes that match the queries | Single-column indexes | Page of 20 read straight from the index: 0.50 → 0.015 ms on 100k rows (`perf.md`). |
| Migrations | Run on every start (`alembic upgrade head && uvicorn`) | Separate release job | One instance, so no race. With several replicas I'd run them once as a release step. |
| DB access | Sync SQLAlchemy in FastAPI's thread pool | Async SQLAlchemy | Simpler to write and test. Cost: threads and connections must be managed carefully (see §5). |
| Connections | Held only while a query runs; pool timeout → 503 + Retry-After | Default behaviour | Found with a load test: holding connections during hashing/waiting exhausted the pool (`perf.md`). |
| Errors | One JSON shape with `request_id` | FastAPI defaults | Clients parse one format; support finds the request in the logs from the id in the error. |
| Hosting | Render (app) + Supabase (Postgres) | AWS EC2 | Free, auto-deploy from `main`, managed TLS. The Docker image runs anywhere if this changes. |

## 5. Failure modes

| What fails | What happens |
|---|---|
| Database unreachable | `/health` returns 503; Render's health check keeps the previous deploy live. |
| All DB connections busy | Request waits up to 5 s, then 503 + `Retry-After: 2` (no 30 s hang). |
| Bad deploy / migration error | Start command fails before uvicorn starts; health check fails; old version stays live. |
| Unexpected exception | Client gets a generic 500 with a request id; the stack trace is logged with the same id. |
| Missing or weak `JWT_SECRET` | App refuses to start (must be 32+ characters). |
| Free-tier sleep (Render) / pause (Supabase) | First request after idle is slow; Supabase pauses after a week without traffic. |

## 6. Testing and delivery

- 64 tests on real PostgreSQL; schema built by the migrations; each test rolled back. ~98% coverage, gate at 90%.
- CI on every PR: ruff, tests, `alembic check`, Docker build + compose smoke test.
- Every change goes through a PR; `main` auto-deploys to Render.
- Performance is measured, not assumed: `EXPLAIN ANALYZE` benchmark and a Locust load test (`perf.md`).

## 7. What I'd do next

1. **Rate-limit `/auth/*`** (Argon2 is deliberately expensive; a login storm is the easiest way to overload the service).
2. **Refresh tokens** with rotation, so access tokens can be shorter-lived.
3. **Keyset pagination** if users ever have thousands of applications.
4. **`pg_trgm` GIN index** for company search if it gets slow.
5. **Metrics** (request rate, p95 latency, pool usage) alongside the logs.
6. **Delete-account endpoint**, to support users removing their data.
