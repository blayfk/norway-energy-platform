# Week 5 setup: monitoring and job hardening

## 1. Create the ops schema
Run `sql/setup/30_ops_tables.sql` in a SQL editor or notebook. It creates `energy.ops` with
`freshness_result`, `dq_result` and two "latest" views.

## 2. New job: `data-monitor` (freshness)
- Task `freshness`, notebook `notebooks/40_ops_freshness`, serverless, source Git on `main`.
- Schedule: cron `0 15 0/6 * * ?`, time zone Europe/Oslo (runs at 00:15, 06:15, 12:15 and 18:15).
- Max concurrent runs: 1.
- Notifications: email on failure.
- It is a separate job on purpose: if `daily-pipeline` breaks, this job still runs and reports stale data.

## 3. Changes to `daily-pipeline`
- Add task `quality_checks`: notebook `notebooks/41_ops_quality`, depends on `gold_fct_zone_hour`, run if all succeeded.
- Retries on the five `ingest_*` tasks only: 2 retries, 10 minutes between attempts. Do not add retries to bronze, silver or gold tasks, they are idempotent and a failure there is not transient.
- Timeout on every task: 60 minutes.
- Max concurrent runs: 1 (two overlapping runs would race on the MERGE).
- Notifications: email on failure.

## 4. Forecast collector
Keep the schedule at every 3 hours. Add email on failure and 2 retries with 5 minutes between attempts.

## 5. First run
Run `data-monitor` once with Run now, then:
```sql
SELECT * FROM energy.ops.v_freshness_latest ORDER BY dataset, zone;
```
After the first `quality_checks` run:
```sql
SELECT * FROM energy.ops.v_dq_latest ORDER BY status DESC, assertion;
```
