# Deploying on Render

The live API runs as a Render **Web Service** (Python) with a Render PostgreSQL database.

| Setting | Value |
|---|---|
| Build command | `pip install -r requirements.txt` |
| Start command | `alembic upgrade head && uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/health` |
| `DATABASE_URL` | Render Postgres URL with the `postgresql+psycopg://` prefix |
| `JWT_SECRET` | 32+ random characters, set only in Render (never in git) |

- Migrations run on every deploy before the app starts; when nothing changed it's a no-op.
- A database created before migrations existed (by the old `create_all`) is adopted automatically: revision `0001` skips creating `applications` if it's already there.
- Migration `0003` deletes rows that existed before user accounts (they have no owner).
