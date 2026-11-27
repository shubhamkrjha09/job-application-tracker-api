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
