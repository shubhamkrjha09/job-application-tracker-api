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
