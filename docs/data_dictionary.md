# Data dictionary

Generated from the table contracts. Every TIMESTAMP is a UTC instant. Key column: `PK` is part of the natural key, `FK` references another table. Nullable: `N` = never null, `Y` = may be null.

When a table changes, update this file in the same pull request. `tests/test_data_dictionary.py` compares the column names here with the `CREATE TABLE` statements in `sql/setup/` and fails on any difference.

## Tables

| Layer | Table | Grain | Natural key | Source |
|---|---|---|---|---|
| Silver | `silver.power_price` | One price per zone per delivery interval | zone, interval_start, resolution | hvakosterstrommen.no (D-006, D-016) |
| Silver | `silver.met_forecast_hourly` | One forecast value per location, issue time and valid time | location_id, issued_at, valid_at | MET locationforecast (every run kept) |
| Silver | `silver.met_observation_hourly` | One observation per station per hour | station_id, observed_at | MET Frost |
| Silver | `silver.power_generation` | One value per zone, interval and production type | zone, interval_start, resolution, production_type | ENTSO-E (A75) |
| Silver | `silver.reservoir_weekly` | One filling value per zone per ISO week | zone, week_start | NVE Magasinstatistikk |
| Gold | `gold.dim_zone` | One row per price zone (NO1 to NO5) | zone | config/zones.csv |
| Gold | `gold.dim_location` | One row per weather location, mapped to a zone | location_id | config/locations.csv |
| Gold | `gold.fct_zone_hour` | One row per zone per UTC hour, no gaps | zone, hour_utc | Silver tables and gold dimensions |
| Gold | `gold.model_prediction` | One backtest prediction per zone, model and hour | zone, model, hour_utc | notebooks/50_model_price_baseline |
| Gold | `gold.model_metric` | One score per zone, model and scope per backtest run | run_at, scope, zone, model | notebooks/50_model_price_baseline |
| Gold | `gold.v_forecast_error` | One row per forecast run, location and valid hour with an observation | location_id, issued_at, valid_at | silver forecast and observation tables |
| Ops | `ops.freshness_result` | One row per dataset (and zone) per freshness run | checked_at, dataset, zone | notebooks/40_ops_freshness |
| Ops | `ops.dq_result` | One row per assertion per quality run | checked_at, assertion | notebooks/41_ops_quality |

## silver.power_price

One price per zone per delivery interval. Natural key: zone, interval_start, resolution. Source: hvakosterstrommen.no (D-006, D-016).

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `zone` | STRING | N | PK | NO1 to NO5, FK to gold.dim_zone |
| `interval_start` | TIMESTAMP | N | PK | Start of the delivery interval, UTC |
| `interval_end` | TIMESTAMP | N |  | Derived from resolution |
| `resolution` | STRING | N | PK | PT60M or PT15M, so both can coexist |
| `price_eur_mwh` | DOUBLE | N |  | Day-ahead price, EUR/MWh (hvakosterstrommen reports EUR/kWh, multiplied by 1000) |
| `_ingested_at` | TIMESTAMP | N |  | Audit: first load into silver, UTC |
| `_updated_at` | TIMESTAMP | N |  | Audit: last upsert, UTC |

## silver.met_forecast_hourly

One forecast value per location, issue time and valid time. Natural key: location_id, issued_at, valid_at. Source: MET locationforecast (every run kept).

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `location_id` | STRING | N | PK | FK to gold.dim_location |
| `issued_at` | TIMESTAMP | N | PK | Forecast run time from the response (UTC), not the fetch time |
| `valid_at` | TIMESTAMP | N | PK | The forecast time step (UTC) |
| `lead_hours` | INT | N |  | Whole hours from the hour of issue to valid_at, so the first step is 0 |
| `temp_c` | DOUBLE | Y |  | air_temperature |
| `wind_speed_ms` | DOUBLE | Y |  | wind_speed |
| `wind_from_deg` | DOUBLE | Y |  | wind_from_direction |
| `cloud_cover_pct` | DOUBLE | Y |  | cloud_area_fraction |
| `humidity_pct` | DOUBLE | Y |  | relative_humidity |
| `pressure_hpa` | DOUBLE | Y |  | air_pressure_at_sea_level |
| `precip_1h_mm` | DOUBLE | Y |  | From next_1_hours; null for the later 6-hourly steps |
| `symbol_code` | STRING | Y |  | Weather symbol from next_1_hours, if present |
| `_ingested_at` | TIMESTAMP | N |  | Audit: first load into silver, UTC |
| `_updated_at` | TIMESTAMP | N |  | Audit: last upsert, UTC |

## silver.met_observation_hourly

One observation per station per hour. Natural key: station_id, observed_at. Source: MET Frost.

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `station_id` | STRING | N | PK | MET station, e.g. SN47300; joins to gold.dim_location.station_id |
| `observed_at` | TIMESTAMP | N | PK | Observation time (UTC) |
| `temp_c` | DOUBLE | Y |  | air_temperature |
| `wind_speed_ms` | DOUBLE | Y |  | wind_speed |
| `wind_from_deg` | DOUBLE | Y |  | wind_from_direction |
| `humidity_pct` | DOUBLE | Y |  | relative_humidity |
| `pressure_hpa` | DOUBLE | Y |  | air_pressure_at_sea_level |
| `precip_1h_mm` | DOUBLE | Y |  | Hourly precipitation total |
| `snow_depth_cm` | DOUBLE | Y |  | surface_snow_thickness. Frost code -1 (no snow) stored as 0; null where the station reports none (Utsira). D-007, D-010 |
| `quality_code` | INT | Y |  | Worst Frost quality code among the elements in the row |
| `_ingested_at` | TIMESTAMP | N |  | Audit: first load into silver, UTC |
| `_updated_at` | TIMESTAMP | N |  | Audit: last upsert, UTC |

## silver.power_generation

One value per zone, interval and production type. Natural key: zone, interval_start, resolution, production_type. Source: ENTSO-E (A75).

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `zone` | STRING | N | PK | NO1 to NO5 |
| `interval_start` | TIMESTAMP | N | PK | Start of the interval, UTC |
| `interval_end` | TIMESTAMP | N |  | End of the interval, UTC |
| `resolution` | STRING | N | PK | As delivered: PT15M for NO2 (D-017) |
| `production_type` | STRING | N | PK | ENTSO-E code, e.g. B12 hydro water reservoir |
| `production_type_name` | STRING | N |  | Readable name |
| `production_group` | STRING | N |  | hydro, wind, thermal, solar or other (config/production_types.csv) |
| `generation_mw` | DOUBLE | N |  | Average actual generation over the interval, MW. Consumption (pumping) series are not stored |
| `_ingested_at` | TIMESTAMP | N |  | Audit: first load into silver, UTC |
| `_updated_at` | TIMESTAMP | N |  | Audit: last upsert, UTC |

## silver.reservoir_weekly

One filling value per zone per ISO week. Natural key: zone, week_start. Source: NVE Magasinstatistikk.

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `zone` | STRING | N | PK | NVE electricity area n is NOn (confirmed by NVE's area list) |
| `week_start` | DATE | N | PK | Monday of the ISO week |
| `week_end` | DATE | N |  | Sunday of the ISO week; the date NVE reports (dato_Id) |
| `iso_year` | INT | N |  |  |
| `iso_week` | INT | N |  |  |
| `fill_pct` | DOUBLE | N |  | Percent. NVE reports a fraction; values above 100 (about 102) are real |
| `capacity_twh` | DOUBLE | Y |  | Reservoir capacity, TWh |
| `energy_twh` | DOUBLE | Y |  | Stored energy, TWh |
| `fill_pct_prev_week` | DOUBLE | Y |  | Percent one week earlier |
| `published_at` | TIMESTAMP | N |  | Wednesday 13:00 Oslo after week_end, in UTC. Use for as-of joins (D-015) |
| `_ingested_at` | TIMESTAMP | N |  | Audit: first load into silver, UTC |
| `_updated_at` | TIMESTAMP | N |  | Audit: last upsert, UTC |

## gold.dim_zone

One row per price zone (NO1 to NO5). Natural key: zone. Source: config/zones.csv.

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `zone` | STRING | N | PK | NO1 to NO5 |
| `zone_name` | STRING | N |  | Descriptive name for dashboards |
| `eic_code` | STRING | N |  | ENTSO-E area code. Only NO2 (10YNO-2--------T) is confirmed by a successful call; verify the others before use |
| `nve_area_id` | INT | N |  | NVE electricity area number (omrnr) |

## gold.dim_location

One row per weather location, mapped to a zone. Natural key: location_id. Source: config/locations.csv.

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `location_id` | STRING | N | PK | e.g. no2_utsira |
| `location_name` | STRING | N |  |  |
| `location_type` | STRING | N |  | forecast_point, station or both |
| `latitude` | DOUBLE | N |  | 4 decimals, as MET asks |
| `longitude` | DOUBLE | N |  |  |
| `elevation_m` | INT | Y |  | Passed to MET as the forecast altitude |
| `zone` | STRING | N |  | FK to gold.dim_zone |
| `station_id` | STRING | Y |  | NO2: Utsira SN47300, Lista SN42160, Hovden - Lundane SN40880 |
| `weight` | DOUBLE | N |  | Weight when averaging locations to a zone; must be above 0 |
| `is_active` | BOOLEAN | N |  | Locations removed from the CSV are deactivated, not deleted |
| `_updated_at` | TIMESTAMP | N |  | Last change, UTC |

## gold.fct_zone_hour

One row per zone per UTC hour, no gaps. Natural key: zone, hour_utc. Source: Silver tables and gold dimensions.

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `zone` | STRING | N | PK | One row per zone per UTC hour, no gaps even where data is missing |
| `hour_utc` | TIMESTAMP | N | PK |  |
| `hour_local` | TIMESTAMP_NTZ | N |  | Europe/Oslo wall-clock time, for presentation only |
| `date_local` | DATE | N |  | Local calendar date |
| `hours_in_local_day` | INT | N |  | 23, 24 or 25; flags clock-change days |
| `price_eur_mwh_avg` | DOUBLE | Y |  | Mean of the intervals within the hour |
| `price_eur_mwh_min` | DOUBLE | Y |  |  |
| `price_eur_mwh_max` | DOUBLE | Y |  |  |
| `price_interval_count` | INT | Y |  | 1 for hourly source, 4 for 15-minute |
| `gen_hydro_mw` | DOUBLE | Y |  | Hourly mean of the quarter-hour values, by production_group. Absent pumped-storage intervals count as 0 (D-018, proposed) |
| `gen_wind_mw` | DOUBLE | Y |  |  |
| `gen_thermal_mw` | DOUBLE | Y |  |  |
| `gen_solar_mw` | DOUBLE | Y |  |  |
| `gen_other_mw` | DOUBLE | Y |  |  |
| `gen_total_mw` | DOUBLE | Y |  | Sum of the groups |
| `obs_temp_c` | DOUBLE | Y |  | Weighted mean across the zone's active stations |
| `obs_wind_speed_ms` | DOUBLE | Y |  |  |
| `obs_precip_mm` | DOUBLE | Y |  |  |
| `obs_snow_depth_cm` | DOUBLE | Y |  | Mean over the stations that report snow depth (Utsira reports none) |
| `fcst_temp_c` | DOUBLE | Y |  | From the forecast run chosen by the cutoff rule (D-002) |
| `fcst_wind_speed_ms` | DOUBLE | Y |  |  |
| `fcst_precip_mm` | DOUBLE | Y |  |  |
| `fcst_issued_at` | TIMESTAMP | Y |  | Which forecast run the fcst_ columns came from |
| `reservoir_fill_pct` | DOUBLE | Y |  | Latest week whose published_at is at or before the hour (no look-ahead) |
| `reservoir_week_start` | DATE | Y |  | Which week that value belongs to |
| `_built_at` | TIMESTAMP | N |  |  |

## gold.model_prediction

One backtest prediction per zone, model and hour. Natural key: zone, model, hour_utc. Source: notebooks/50_model_price_baseline.

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `zone` | STRING | N | PK | NO1 to NO5 |
| `model` | STRING | N | PK | naive_d1, naive_w1, naive_blend, level_shape, ridge_cal, ridge_wx, ridge_lvl, ridge_lvl_wx, ridge_rel, ridge_rel_wx |
| `hour_utc` | TIMESTAMP | N | PK | Hour being predicted |
| `date_local` | DATE | N |  | Oslo delivery date |
| `y_true` | DOUBLE | N |  | Day-ahead price, EUR/MWh |
| `y_pred` | DOUBLE | N |  | Prediction made as of 10:00 Oslo the day before (D-022) |

## gold.model_metric

One score per zone, model and scope per backtest run. Natural key: run_at, scope, zone, model. Source: notebooks/50_model_price_baseline.

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `run_at` | TIMESTAMP | N |  | When the backtest ran, UTC; history is kept |
| `data_through` | DATE | N |  | Last delivery date in the backtest |
| `scope` | STRING | Y |  | all_days (models without weather) or forecast_days (all models, days with a stored forecast) |
| `zone` | STRING | N |  |  |
| `model` | STRING | N |  |  |
| `n_hours` | BIGINT | N |  | Hours scored, common to all compared models |
| `mae` | DOUBLE | N |  | Mean absolute error, EUR/MWh |
| `rmse` | DOUBLE | N |  |  |
| `bias` | DOUBLE | N |  | Mean of prediction minus actual |
| `mae_vs_baseline_pct` | DOUBLE | Y |  | Change in MAE against naive_d1, negative is better |

## gold.v_forecast_error

One row per forecast run, location and valid hour with an observation. Natural key: location_id, issued_at, valid_at. Source: silver forecast and observation tables.

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `location_id` | STRING | N |  | View: every stored forecast run joined to the station observation for the same hour |
| `zone` | STRING | N |  |  |
| `issued_at` | TIMESTAMP | N |  | Forecast run time |
| `valid_at` | TIMESTAMP | N |  |  |
| `lead_hours` | INT | N |  |  |
| `fcst_temp_c` | DOUBLE | Y |  |  |
| `obs_temp_c` | DOUBLE | Y |  |  |
| `temp_error_c` | DOUBLE | Y |  | Forecast minus observation |
| `fcst_wind_speed_ms` | DOUBLE | Y |  |  |
| `obs_wind_speed_ms` | DOUBLE | Y |  |  |
| `wind_error_ms` | DOUBLE | Y |  | Forecast minus observation |
| `fcst_precip_mm` | DOUBLE | Y |  |  |
| `obs_precip_mm` | DOUBLE | Y |  |  |
| `precip_error_mm` | DOUBLE | Y |  | Alignment of MET and Frost precipitation hours is assumed, not verified |

## ops.freshness_result

One row per dataset (and zone) per freshness run. Natural key: checked_at, dataset, zone. Source: notebooks/40_ops_freshness.

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `checked_at` | TIMESTAMP | N |  | When the monitor ran, UTC |
| `dataset` | STRING | N |  | prices, generation, observations, forecasts, reservoir or fct_zone_hour |
| `zone` | STRING | Y |  | Null for datasets not keyed by zone |
| `latest_utc` | TIMESTAMP | Y |  | Latest data point found (for prices: the end of the last interval) |
| `age_hours` | DOUBLE | Y |  | Hours since latest_utc; negative for prices means coverage ahead of now |
| `status` | STRING | N |  | OK, WARN or FAIL |
| `detail` | STRING | Y |  | Human-readable reason |

## ops.dq_result

One row per assertion per quality run. Natural key: checked_at, assertion. Source: notebooks/41_ops_quality.

| Column | Type | Null | Key | Description |
|---|---|---|---|---|
| `checked_at` | TIMESTAMP | N |  | When the assertions ran, UTC |
| `assertion` | STRING | N |  | Assertion name from energy_platform.ops.quality |
| `severity` | STRING | N |  | error fails the job, warn is recorded only |
| `violations` | BIGINT | N |  | Count of violating rows or groups |
| `status` | STRING | N |  | OK, WARN or FAIL |
| `description` | STRING | Y |  | What the assertion checks |
