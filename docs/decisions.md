# Decisions

# Decisions

| ID | Decision | Choice | Reason |
|---|---|---|---|
| D-001 | Price currency | EUR only | Source currency; NOK conversion can be a later silver table |
| D-002 | Forecast cutoff | Latest forecast run issued at or before 10:00 Oslo time on the day before delivery | Leaves a margin before the day-ahead auction closes, so models never see later information. Verify the current gate-closure time |
| D-003 | Load and cross-border flows | Deferred | Add after the core pipeline works |
| D-004 | Market type column | Not added | Add only if intraday prices are introduced |
| D-005 | Ingestion location | Inside Databricks (first Job task), with GitHub Actions as fallback | Outbound test on 2026-12-09 reached all sources |
| D-006 | Price source | hvakosterstrommen.no as the bridge while ENTSO-E's API was returning backend timeouts | Same Nord Pool day-ahead prices; ENTSO-E module to be added behind the same silver schema once the API is stable |
| D-007 | Snow depth column | Add nullable snow_depth_cm to silver.met_observation_hourly, and later obs_snow_depth_cm to gold.fct_zone_hour | Hovden and Lista report snow depth, Utsira does not. MET's compact forecast has no snow depth, so it is an observation only |
| D-008 | Forecast collection | Start collecting MET forecasts as early as possible, several times a day, storing every run with its issue time | Forecasts cannot be backfilled, so history for the week 6 forecast-error analysis only exists from the day collection starts |
| D-009 | Observation values | Instantaneous readings plus the hourly precipitation total (sum(precipitation_amount PT1H)) | Matches what MET's forecast predicts, so forecast and observation compare fairly. Hourly means and gusts can be added later |
| D-010 | Snow depth code -1 | Stored as 0 cm in silver.met_observation_hourly | Frost documents -1 as "no snow". Other negative values are rejected |
| D-011 | Weather locations for NO2 | Utsira (SN47300), Lista (SN42160), Hovden - Lundane (SN40880) | Covers maritime wind and rain, southern coast, and inland cold and snow |
| D-012 | Zone weather aggregation | Equal weights (1.0) per location for now | Simple starting point; weighting by generation or demand location can be revisited |
| D-013 | Forecast collector cadence | Every 3 hours, Europe/Oslo | Several runs per day are needed for the forecast-error analysis; forecasts cannot be backfilled |
| D-014 | NVE reservoir source | biapi.nve.no Magasinstatistikk, HentOffentligData | The older nvebiapi.nve.no host is deprecated and no longer reachable |
| D-015 | Reservoir week convention | week_end is the Sunday NVE reports (dato_Id); week_start is the Monday; fill stored as percent; published_at is Wednesday 13:00 Oslo time after week_end | Verified against NVE's records and next-publication field. published_at prevents as-of joins from using a value before it was public |
| D-016 | Price source after ENTSO-E recovered | Keep hvakosterstrommen.no for prices; use ENTSO-E for generation (and later load and flows) | Same Nord Pool prices, already working. Two writers to one silver table would overwrite each other; ENTSO-E prices can be added as a cross-check later |
| D-017 | Generation resolution | Stored as delivered (PT15M for NO2); gold averages to the hour | Quarter-hour data is the source truth; resolution is part of the key |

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