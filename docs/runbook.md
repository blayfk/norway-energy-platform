# Runbook

Where to look first: **Jobs > run history** for the failing task, then `energy.ops.v_freshness_latest` and `energy.ops.v_dq_latest`.
Every task is idempotent, so the usual fix is "fix the cause, re-run the task".

| Signal | Likely cause | What to do |
|---|---|---|
| Freshness FAIL `prices` | Daily pipeline failed or hvakosterstrommen.no was unreachable | Re-run `ingest_prices`, `bronze_prices`, `silver_prices`, then `gold_fct_zone_hour` |
| Freshness WARN `prices` (after 15:00 Oslo) | Tomorrow's prices not published yet, or the 14:30 run was early | Wait one hour and re-run the pipeline's price chain |
| Freshness FAIL `generation` | ENTSO-E timeouts (HTTP 400/999) or HTTP 5xx | Re-run `ingest_generation` chain later; the fetcher already retries |
| Freshness FAIL `observations` | Frost down, or the ingest window did not reach recent days | Re-run `ingest_observations` chain |
| Freshness FAIL `forecasts` | `forecast-collector` stopped or MET returned errors | Check that job's run history; forecasts cannot be backfilled, so fix quickly |
| Freshness FAIL `reservoir` | NVE host unreachable or published late | Re-run `ingest_reservoir` chain; NVE publishes Wednesdays around 13:00 Oslo |
| Freshness FAIL `fct_zone_hour` | `gold_fct_zone_hour` did not run | Re-run it (default window rebuilds 14 days) |
| DQ FAIL `*_unique_keys` | A MERGE key changed, or a table was loaded twice by another path | Stop the pipeline, inspect duplicates, fix the loader, rebuild |
| DQ FAIL `fct_no_hour_gaps` / `fct_complete_local_days` | Gold rebuild window cut a day | Re-run notebook 32 with `start` one day before the affected Oslo date |
| DQ FAIL `fct_*_no_lookahead` | The D-002 or D-015 rule was broken in the SQL | Treat as a bug: models trained on this table would leak |
| DQ WARN `fct_no_internal_price_holes` | A day of prices was never loaded | Backfill with `05_ingest_prices` (`start`, `end`), then bronze, silver, gold |
| DQ WARN `generation_complete_days_except_b10` | ENTSO-E delivered an incomplete day | Re-run `ingest_generation` for that date; if it persists, record it as a source gap |

Manual backfill rule: start one day before the Oslo date you care about, because windows are UTC and the Oslo day starts an hour or two earlier.
After any backfill, re-run `gold_fct_zone_hour` for the same window, then `41_ops_quality`.
