# Learning log

## Step 1 — Restructure into an `app/` package
- **What:** split the single `main.py` into `core/` (settings), `db/` (engine, session, tables), `schemas/` (Pydantic models), `services/` (business logic) and `api/routes/` (HTTP layer). Root `main.py` now only re-exports `app`, so the Render start command `uvicorn main:app` still works.
- **Why:** routes only translate HTTP ↔ Python; services hold the logic and have no FastAPI imports, so they can be unit-tested and reused. Settings come from env vars via pydantic-settings instead of a hard-coded URL.
- **Watch out:** behaviour is unchanged on purpose (same paths, status codes, 404/422). `create_all` on startup is still there; it goes away when Alembic is added.
