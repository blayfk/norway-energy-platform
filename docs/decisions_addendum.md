## D-018: Pumped storage (B10) gaps
Status: proposed (confirm in week 4 against the consumption series).
Pumped storage reports only while it generates, so absent intervals are normal (B10: 4,222 rows against 5,036 for the other production types over the same period).
Rule: in gold.fct_zone_hour an absent B10 interval counts as 0 MW. Any other production type that is missing minutes in an hour makes the generation columns null for that hour, so a low total is never silently wrong. Generation check 3 excludes B10.

## D-019: fct_zone_hour build rules (week 4)
- Spine: every UTC hour in the rebuilt window for each zone, so missing data shows up as null, never as a missing row.
- Price: mean, min and max of the intervals in the hour (works for PT60M and PT15M).
- Generation: hourly mean MW = sum(MW x minutes) / 60 per production group (hydro, wind, thermal, solar, other).
- Weather observations: weighted mean over the zone's active stations; null-aware per variable.
- Forecast: per location the latest run issued at or before 10:00 Oslo the day before the delivery day (D-002), then weighted mean over active forecast locations. fcst_issued_at records the run used.
- Reservoir: latest week with published_at at or before the hour (D-015).
- Writes use MERGE on (zone, hour_utc); the notebook rebuilds the last 14 days by default and is the backfill tool via start and end.
