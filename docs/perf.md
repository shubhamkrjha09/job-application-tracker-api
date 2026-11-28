# Performance notes

## List query indexes (migration 0004)

**Setup:** local PostgreSQL, 100,000 applications (50 users × 2,000), random statuses and dates over a year, `ANALYZE` run. Measured with `scripts/benchmark_list_query.py`: `EXPLAIN ANALYZE` execution time, 50 runs per query with a random user each time. Same data before and after.

| Query (what `GET /applications` runs) | Before (only `user_id` index) | After (composite indexes) |
|---|---|---|
| Newest 20 of a user's applications | 0.496 ms median · Sort of all the user's rows | **0.015 ms** · Index Scan (~33×) |
| Newest 20 with `status=Interview` | 0.327 ms · Sort | **0.014 ms** · Index Scan (~23×) |
| `count(*)` for `total` with status filter | 0.282 ms · Bitmap Heap Scan | **0.023 ms** · Index Only Scan (~12×) |

**Why it's faster:** before, Postgres fetched every row of the user, then sorted them to keep 20. With `(user_id, status, created_at, id)` the rows are already stored in the order the API returns them, so it reads exactly 20 index entries and stops. The count can be answered from the index alone.

**Also removed:** `ix_applications_id`, a duplicate of the primary key index (cost on every write, never used), and the single-column `user_id` index, now covered by the composite indexes' first column.

**Honest caveats:** these are database execution times on a laptop, not end-to-end API latency. At 2,000 rows per user the absolute gain is small; it grows with rows per user because the "before" plan sorts all of them. Offset pagination gets slower for very deep pages; keyset (cursor) pagination would fix that if it ever mattered.

### Raw output
Before:
```
rows: 100,000  users: 50  indexes: applications_pkey, ix_applications_id, ix_applications_user_id

list, newest first (default page)      median   0.496 ms   p95   0.607 ms   plan: Sort
filter by status, newest first         median   0.327 ms   p95   0.382 ms   plan: Sort
count for status filter (total)        median   0.282 ms   p95   0.323 ms   plan: Bitmap Heap Scan
```
After:
```
rows: 100,000  users: 50  indexes: applications_pkey, ix_applications_user_created, ix_applications_user_status_created

list, newest first (default page)      median   0.015 ms   p95   0.022 ms   plan: Index Scan using ix_applications_user_created
filter by status, newest first         median   0.014 ms   p95   0.017 ms   plan: Index Scan using ix_applications_user_status_created
count for status filter (total)        median   0.023 ms   p95   0.031 ms   plan: Index Only Scan using ix_applications_user_status_created
```

## Load test (Step 11)

**Setup:** `loadtest/locustfile.py` (Locust). Each simulated user registers, logs in, creates 20 applications, then browses with 0.5–2 s think time: mostly listing and filtering, sometimes opening, adding or updating one. API run locally like on Render: one uvicorn worker, local PostgreSQL, fresh migrated database, Apple M5 laptop. 60 s per run. Run it yourself:

```bash
locust -f loadtest/locustfile.py --host http://127.0.0.1:8000 --headless -u 300 -r 30 -t 60s --only-summary
```

### 50 users: healthy
| Endpoint | Requests | Failures | p50 ms | p95 ms | p99 ms | req/s |
|---|---|---|---|---|---|---|
| /auth/login | 50 | 0 | 130 | 160 | 180 | 0.8 |
| /auth/register | 50 | 0 | 200 | 280 | 290 | 0.8 |
| GET /applications | 1148 | 0 | 7 | 11 | 21 | 19.4 |
| GET /applications/{id} | 377 | 0 | 6 | 10 | 33 | 6.4 |
| GET /applications?status | 385 | 0 | 7 | 11 | 71 | 6.5 |
| PATCH /applications/{id} | 184 | 0 | 8 | 13 | 31 | 3.1 |
| POST /applications | 1189 | 0 | 11 | 25 | 55 | 20.1 |
| Aggregated | 3383 | 0 | 8 | 29 | 170 | 57.2 |

### 300 users, before the fix: the pool collapses
| Endpoint | Requests | Failures | p50 ms | p95 ms | p99 ms | req/s |
|---|---|---|---|---|---|---|
| /auth/login | 60 | 0 | 400 | 630 | 30000 | 1.9 |
| /auth/register | 66 | 6 | 530 | 30000 | 30000 | 2.0 |
| POST /applications | 183 | 33 | 310 | 30000 | 30000 | 5.7 |
| Aggregated | 309 | 39 | 360 | 30000 | 30000 | 9.6 |

Every error in the server log was the same: `QueuePool limit of size 5 overflow 10 reached, connection timed out, timeout 30.00`. Requests waited 30 s for a database connection, then failed with 500.

**Root cause:** requests held a database connection while doing slow work that didn't need it:
1. Argon2 password hashing on register/login ran while the session already had a connection.
2. `get_current_user` loaded the user, then the request waited for a free thread to run the route, still holding the connection.
3. `db.refresh()` after `commit()` started a new transaction that kept a connection until `get_db`'s cleanup ran. Cleanup also needs a free thread, so under load it waited while holding the connection.

With 15 connections and 40 worker threads, a burst parks every connection in one of those waits: a convoy.

**Fixes (each one measured; the last made the difference):**
- Hash before the first query on register; release the connection before verifying on login.
- `get_current_user` detaches the user and releases the connection immediately.
- `expire_on_commit=False` + `eager_defaults` (`INSERT/UPDATE ... RETURNING`): no `refresh()`, the connection goes back at `commit()`; read services end their transaction right after the query.
- Pool settings configurable (`DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT` = 5 s), `pool_pre_ping`, and a pool timeout now returns **503 + Retry-After** instead of hanging 30 s and returning 500.

### 300 users, after the fix
| Endpoint | Requests | Failures | p50 ms | p95 ms | p99 ms | req/s |
|---|---|---|---|---|---|---|
| /auth/login | 300 | 0 | 570 | 1000 | 1000 | 5.1 |
| /auth/register | 300 | 0 | 760 | 960 | 1000 | 5.1 |
| GET /applications | 5419 | 0 | 3 | 20 | 260 | 91.7 |
| GET /applications/{id} | 1764 | 0 | 3 | 9 | 250 | 29.8 |
| GET /applications?status | 1791 | 0 | 3 | 9 | 260 | 30.3 |
| PATCH /applications/{id} | 891 | 0 | 4 | 10 | 240 | 15.1 |
| POST /applications | 6910 | 0 | 340 | 960 | 1100 | 116.9 |
| Aggregated | 17375 | 0 | 5 | 710 | 1000 | 293.9 |

**Result:** 0 failures out of 17,375 requests (was 12.6% failing), throughput 9.6 → 294 req/s (~30×), list page p50 3 ms / p95 20 ms. Register/login stay around 0.5–1 s during the burst because 300 users sign up within 10 s and Argon2 is deliberately expensive; in real traffic signups are rare and would be rate-limited.

**Caveats:** laptop numbers with a local database; Render free (0.1 CPU) + Supabase in another region will be slower in absolute terms. The fix is what carries over: connections are now held only while a query runs.
