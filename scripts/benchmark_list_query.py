"""Benchmark the GET /applications queries with EXPLAIN ANALYZE.

Usage (use a throwaway database, never production):
    DATABASE_URL=postgresql+psycopg://USER@localhost:5432/jobtracker_bench \
        python -m scripts.benchmark_list_query --seed --users 50 --per-user 2000
    python -m scripts.benchmark_list_query          # measure again on the same data

Prints the median execution time of each query over --runs runs, plus the top plan node.
"""

import argparse
import random
import statistics

from sqlalchemy import create_engine, text

from app.core.config import settings

QUERIES = {
    "list, newest first (default page)": """
        SELECT * FROM applications WHERE user_id = :u
        ORDER BY created_at DESC, id DESC LIMIT 20""",
    "filter by status, newest first": """
        SELECT * FROM applications WHERE user_id = :u AND status = 'Interview'
        ORDER BY created_at DESC, id DESC LIMIT 20""",
    "count for status filter (total)": """
        SELECT count(*) FROM applications WHERE user_id = :u AND status = 'Interview'""",
}


def seed(conn, users: int, per_user: int) -> None:
    conn.execute(text("TRUNCATE applications, users RESTART IDENTITY CASCADE"))
    conn.execute(
        text(
            "INSERT INTO users (email, hashed_password) "
            "SELECT 'bench' || g || '@example.com', 'x' FROM generate_series(1, :n) g"
        ),
        {"n": users},
    )
    conn.execute(
        text(
            """
            INSERT INTO applications (user_id, company, role, status, created_at, updated_at)
            SELECT u.id,
                   'Company ' || (random() * 5000)::int,
                   'Backend Engineer',
                   (ARRAY['Applied','Applied','Applied','Interview','Offer','Rejected','Rejected'])
                       [1 + floor(random() * 7)::int],
                   now() - random() * interval '365 days',
                   now()
            FROM users u, generate_series(1, :per_user)
            """
        ),
        {"per_user": per_user},
    )
    conn.execute(text("ANALYZE applications"))


def measure(conn, runs: int) -> None:
    user_ids = [r[0] for r in conn.execute(text("SELECT id FROM users"))]
    rows = conn.execute(text("SELECT count(*) FROM applications")).scalar()
    indexes = [
        r[0]
        for r in conn.execute(
            text("SELECT indexname FROM pg_indexes WHERE tablename = 'applications' ORDER BY 1")
        )
    ]
    print(f"rows: {rows:,}  users: {len(user_ids)}  indexes: {', '.join(indexes)}\n")
    for name, sql in QUERIES.items():
        times, plan_top = [], ""
        for _ in range(runs):
            plan = conn.execute(
                text("EXPLAIN (ANALYZE, FORMAT JSON) " + sql), {"u": random.choice(user_ids)}
            ).scalar()[0]
            times.append(plan["Execution Time"])
            node = plan["Plan"]
            while node.get("Plans") and node["Node Type"] in ("Limit", "Aggregate"):
                node = node["Plans"][0]
            plan_top = node["Node Type"] + (f" using {node['Index Name']}" if "Index Name" in node else "")
        print(
            f"{name:38s} median {statistics.median(times):7.3f} ms   p95 "
            f"{sorted(times)[int(len(times) * 0.95) - 1]:7.3f} ms   plan: {plan_top}"
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", action="store_true")
    parser.add_argument("--users", type=int, default=50)
    parser.add_argument("--per-user", type=int, default=2000)
    parser.add_argument("--runs", type=int, default=50)
    args = parser.parse_args()

    random.seed(42)
    engine = create_engine(settings.database_url)
    with engine.begin() as conn:
        if args.seed:
            seed(conn, args.users, args.per_user)
        conn.execute(text("SELECT 1 FROM applications LIMIT 1"))  # warm up
        measure(conn, args.runs)


if __name__ == "__main__":
    main()
