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

## D-018: Pumped storage (B10) gaps count as 0 MW (confirmed 2026-12-26)
Pumped storage reports generation only while generating. An absent B10 generation interval is therefore treated as 0 MW in the gold hourly sums, and the consumption (pumping) series stay out of silver.
Confirmed against the raw ENTSO-E files for NO2 (notebook 90): of 5,336 quarter-hours, 4,254 have a generation value and 1,082 have a pumping value. No interval has both and none has neither, so every gap is pumping, not missing data.
Why: counting B10 as null would make the generation total null for about 20 % of hours for no reason.

## D-019: fct_zone_hour build rules (week 4)
- Spine: every UTC hour in the rebuilt window for each zone, so missing data shows up as null, never as a missing row.
- Price: mean, min and max of the intervals in the hour (works for PT60M and PT15M).
- Generation: hourly mean MW = sum(MW x minutes) / 60 per production group (hydro, wind, thermal, solar, other).
- Weather observations: weighted mean over the zone's active stations; null-aware per variable.
- Forecast: per location the latest run issued at or before 10:00 Oslo the day before the delivery day (D-002), then weighted mean over active forecast locations. fcst_issued_at records the run used.
- Reservoir: latest week with published_at at or before the hour (D-015).
- Writes use MERGE on (zone, hour_utc); the notebook rebuilds the last 14 days by default and is the backfill tool via start and end.

## D-020: Monitoring design
Freshness monitor runs as its own job (data-monitor, every 6 hours, Europe/Oslo) so it still runs when daily-pipeline fails. Quality assertions are the last task of daily-pipeline.
Thresholds: prices must cover today (tomorrow after 15:00 Oslo is a warning); generation and observations warn at 12 h and fail at 36 h; forecasts at 7 h and 13 h; reservoir at 8 and 10 days; gold at 30 h and 50 h.
A FAIL raises an error so the job failure email fires; WARN is only recorded in energy.ops.
Why: a monitor inside the pipeline cannot report that the pipeline did not run.

## D-021: Known source gap, B18
ENTSO-E has only 92 of 96 quarter-hours for B18 (wind offshore) on 2026-11-23, so one hour is missing. Not backfilled. gen_total_mw is null for that hour in gold under the D-019 rule, and the completeness assertion (generation_complete_days_except_b10) stays a warning.
Why: a source gap, not a pipeline fault; null is safer than a silently low total.


## D-022: Modelling information rule
Predictions for delivery day D are made as of 10:00 Oslo on D-1. Allowed inputs: prices up to D-1, weather forecasts for D chosen by the D-002 cutoff, reservoir filling 48 hours before the target hour. A test changes all later data and asserts earlier predictions do not move.

## D-023: Baseline models and scoring
Baselines are naive_d1 (24 h earlier), naive_w1 (168 h earlier) and their mean. Learned models are ridge regressions (ridge_cal; ridge_wx with weather, trained on observed and applied to forecast weather). Rolling-origin backtest with at least 21 days of history, scored on the hours common to all models with MAE, RMSE and bias; the reference is naive_d1.

## D-024: Model job separate from the data pipeline
The backtest runs in its own weekly job (model-backtest) and writes gold.model_prediction and gold.model_metric. It is not a task in daily-pipeline, so a model failure cannot block data builds. Forecast error is analysed from gold.v_forecast_error (every stored forecast run joined to station observations).

## D-025: Price-level-aware models (version 2)
The first backtest showed the level-anchored ridge models over-predicting by about 20 EUR/MWh when prices fell by more than 40 % in December. Added level_shape (yesterday's mean plus typical hourly deviation), ridge_lvl and ridge_lvl_wx (yesterday's mean and the 7-day mean as features, rolling 28-day training window). v1 models stay for comparison. Metrics carry a scope: all_days (models without weather) and forecast_days (all models).

## D-026: Relative-target ridge (version 3)
The v2 ridge models were still biased upwards (+14 to +26 EUR/MWh) in a falling market. Added ridge_rel and ridge_rel_wx, which predict the price relative to yesterday's mean so the level carries over one-for-one. Notebook-to-table column lists are checked by tests/test_notebook_contracts.py after a missing scope column loaded nulls.

## D-027: Modelling conclusion, 25 Dec 2026
naive_d1 remains the best model: MAE 19.3 EUR/MWh over 455 hours, 18.5 on forecast days (263 hours). The learned models are unbiased after D-026 but about 33 % worse, and weather features add no skill yet.
The work is time-boxed. Revisit with months of data, load and cross-border flows, and per-location bias-corrected wind forecasts (forecast wind bias: Hovden about +1.2, Lista about +1.0, Utsira about -0.5 m/s).
Why: about 6 weeks of prices and 2 weeks of forecasts in a falling market; persistence is hard to beat.