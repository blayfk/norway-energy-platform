# Norway energy and weather data platform
[![ci](https://github.com/blayfk/norway-energy-platform/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/blayfk/norway-energy-platform/actions/workflows/ci.yml)

A data engineering project that joins Norwegian day-ahead power prices with weather, reservoir and generation data. It runs on Databricks (Python, PySpark, SQL) and asks: how well do weather and reservoir conditions explain price differences in Norway's price zones, and can they help predict the next day's prices?

Current scope: price zone **NO2**, with weather from three locations. More zones can be added through configuration.

![Daily day-ahead price for NO2 with the daily min-max band](docs/images/dashboard_prices.png)

## What it does

- **Collects** prices, weather forecasts, weather observations, hydro and wind generation, and reservoir filling from five public sources, on a schedule, as immutable raw files.
- **Builds** a medallion model in Unity Catalog: bronze (as received), silver (typed, UTC, deduplicated), gold (one row per zone and hour).
- **Monitors itself**: a freshness job and 16 data-quality assertions write their results to tables and to the dashboard, and a failing check fails the job so an email goes out.
- **Models** the next-day price with baselines and ridge regressions in a leak-proof rolling backtest, and measures how good MET's weather forecasts actually are.

## Architecture

```mermaid
flowchart LR
  MET["MET Norway<br/>forecasts and Frost observations"] --> ING
  HVA["hvakosterstrommen.no<br/>day-ahead prices"] --> ING
  ENTSOE["ENTSO-E<br/>generation per type"] --> ING
  NVE["NVE<br/>weekly reservoir filling"] --> ING
  ING["Python ingestion<br/>cached, retried, raw files"] --> RAW[("Raw Volume<br/>files as fetched")]
  RAW --> BRONZE["Bronze<br/>Auto Loader, Delta"]
  BRONZE --> SILVER["Silver<br/>PySpark, UTC, deduplicated"]
  SILVER --> GOLD["Gold<br/>fct_zone_hour: one row per zone and hour"]
  GOLD --> MODEL["Price models<br/>weekly backtest"]
  GOLD --> DASH["AI/BI dashboard"]
  MODEL --> DASH
  SILVER --> OPS["Ops<br/>freshness and quality results"]
  GOLD --> OPS
  OPS --> DASH
```

The detailed diagram, the job list and the design principles are in [docs/architecture.md](docs/architecture.md). Every column is described in [docs/data_dictionary.md](docs/data_dictionary.md).

- **Raw files stay immutable.** Every fetch is its own timestamped file, so any layer can be rebuilt from scratch.
- **Bronze** keeps each record or file as received. **Silver** parses, types, converts to UTC and deduplicates with `MERGE`, so reruns are safe. **Gold** holds dimensions and facts keyed by price zone.
- **All timestamps are UTC internally.** Oslo time is only used for request windows and presentation. Clock-change days (23 and 25 hours) are tested.
- **Forecasts are versioned.** Every MET forecast run is stored with its issue time, which makes forecast error measurable.
- **Missing data is null, never a missing row.** The gold table has a row for every hour, so gaps show up in the checks instead of disappearing.

## Data sources

| Source | What | How often |
|---|---|---|
| MET Norway locationforecast | Hourly forecasts for three locations, every run kept | Every 3 hours |
| MET Norway Frost | Hourly observations from three stations | Daily |
| hvakosterstrommen.no | Day-ahead prices per zone (Nord Pool prices), see D-006 and D-016 | Daily |
| ENTSO-E Transparency Platform | Generation per production type (15-minute data) | Daily |
| NVE Magasinstatistikk | Weekly reservoir filling per zone | Daily check, stored when changed |

NO2 weather locations: Utsira (SN47300, maritime wind and rain), Lista (SN42160, southern coast) and Hovden - Lundane (SN40880, inland, 841 m).

## Data quality and monitoring

- **Freshness** (`notebooks/40_ops_freshness.py`, job `data-monitor` every 6 hours) checks that each dataset is recent enough: prices must cover today, generation and observations warn at 12 h and fail at 36 h, forecasts at 7 h and 13 h, reservoir at 8 and 10 days, gold at 30 h and 50 h. It is a separate job so it still runs when the pipeline does not.
- **Quality assertions** (`notebooks/41_ops_quality.py`, last task of `daily-pipeline`) run 16 checks on gold: no hour gaps, no internal price holes, complete local days, no forecast look-ahead, consistent generation totals and more. An error fails the job; a warning is recorded.
- Results are stored in `energy.ops.freshness_result` and `energy.ops.dq_result` and shown on the dashboard. What to do when something fails is in [docs/runbook.md](docs/runbook.md).

![Pipeline health tile on the dashboard](docs/images/dashboard_pipeline_health.png)

One warning is expected and documented: ENTSO-E has only 92 of 96 quarter-hours for offshore wind on 2026-11-23, so that hour has no generation total (D-021).

## Results so far

Everything below is NO2, about six weeks of prices and two weeks of stored forecasts, so treat it as a first look and not as a finding about the market.

**Prices follow a daily shape, and weekdays differ from weekends.** Weekday prices peak around the morning (08-09) and evening (17-18) hours; weekends are flatter and lower.

![Average price by local hour, weekdays against weekends](docs/images/dashboard_hourly_profile.png)

**Persistence is hard to beat.** The rolling backtest predicts day D as of 10:00 Oslo on D-1 (D-022). Predicting "the same hour yesterday" (`naive_d1`) had the lowest error: MAE 19.3 EUR/MWh over 455 hours, 18.5 on the 263 hours that have stored weather forecasts. The best learned model (`ridge_rel`, which predicts the price relative to yesterday's mean) was unbiased but about 33 % worse, and adding weather forecasts did not help yet.

![Model leaderboard from the latest backtest](docs/images/dashboard_leaderboard.png)

The cause is visible in the data: prices fell from about 230 EUR/MWh in early December to about 130 before Christmas, so models trained on older history over-predicted (bias +21 to +28 EUR/MWh). Relative targets removed the bias but not the extra variance. This is recorded as D-025 to D-027, with what to try next: more months of data, load and cross-border flows, and bias-corrected wind forecasts.

![Last seven days: actual price against the naive baseline](docs/images/dashboard_last7days.png)

**MET's forecasts are good for temperature and show a wind bias.** Temperature MAE is 0.4 to 0.8 °C at Utsira and up to 1.5 °C at Hovden for 48 h+ lead times. Wind MAE is about 1.3 to 1.7 m/s up to 47 h and grows beyond that. The wind forecast is biased by location: about +1.2 m/s at Hovden, +1.0 at Lista and -0.5 at Utsira. Precipitation is left out because the forecast and observation hours were not verified to align.

![Forecast error by lead time](docs/images/dashboard_forecast_error.png)

## Repository layout

```
config/         locations.csv, zones.csv: weather locations and price zones
ingestion/      plain Python fetchers (no Spark): prices, MET forecast, Frost, NVE, ENTSO-E
src/energy_platform/
  silver/       parsers and Spark transforms per dataset, MERGE builder
  gold/         dim_location, dim_zone, fct_zone_hour (SQL builder)
  ops/          freshness rules and quality assertions
  models/       price baselines and rolling backtest (pandas and numpy)
  utils/        time helpers (Oslo day windows, 23/25-hour days)
notebooks/      thin Databricks notebooks: 0x ingest, 1x bronze, 2x silver, 3x gold, 4x ops, 5x models
sql/
  setup/        DDL, run in numeric order
  checks/       data-quality queries
  dashboards/   the eight dashboard queries
resources/      Databricks job definitions (reference)
tests/          unit tests, Spark tests, and real API responses as fixtures
docs/           decisions, architecture, data dictionary, modelling notes, runbook, setup guides
.github/        CI workflow
```

## Local setup

Requires Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows Git Bash: source .venv/Scripts/activate
python -m pip install -e ".[dev,models]"
ruff check . && ruff format --check . && pytest -q
```

Spark tests are skipped unless PySpark and Java are installed (`pip install -e ".[spark]"`). The `tzdata` dependency matters on Windows, which has no built-in time zone database.

Credentials go in a git-ignored `.env` file (see `.env.example`). Quote values that contain spaces:

```
FROST_CLIENT_ID=...
MET_USER_AGENT="app-name/0.1 contact-address"
ENTSOE_TOKEN=...
```

Run the fetchers locally:

```bash
python -m ingestion.hvakosterstrommen --zone NO2 --start 2026-11-01 --end 2026-11-30 --out data/raw
python -m ingestion.met_forecast --out data/raw
python -m ingestion.frost_observations --start 2026-11-01 --end 2026-12-01 --out data/raw
```

## Databricks setup

1. Create a workspace and connect this repository as a Git folder (use `main` for scheduled jobs).
2. In the SQL Editor, run every file in `sql/setup/` in numeric order (catalog, silver, gold, ops and model tables).
3. Create the jobs (see `resources/` and [docs/week5_setup.md](docs/week5_setup.md)):
   - **forecast-collector**: `06_ingest_met_forecast`, every 3 hours, Europe/Oslo. Forecasts cannot be fetched for past runs, so keep it running.
   - **daily-pipeline**: ingest, bronze, silver, gold and the quality assertions, daily at 14:30 Europe/Oslo. Keep `start` and `end` blank in the notebooks so the daily default applies.
   - **data-monitor**: freshness checks every 6 hours.
   - **model-backtest**: `50_model_price_baseline`, weekly. Separate from the pipeline so a model failure cannot block the data (D-024).
4. Build the dashboard from the queries in `sql/dashboards/` (layout in [docs/week6_setup.md](docs/week6_setup.md)).

Never put credentials in a committed file. Job parameters are visible to anyone with workspace access.

## Environment notes

- Databricks Free Edition (serverless only, non-commercial use). It has no `CHECK` constraints, so rules are enforced by the quality assertions instead.
- Clock-change days checked on real data: 29 March 2026 has 23 hourly prices and 25 October 2026 has 25.
- Frost reports snow depth -1 for "no snow", stored as 0 cm in silver.

## Testing

Real API responses are saved in `tests/fixtures/` (see its README) and the parsers are tested against them, including clock-change days, 15-minute data, duplicate fetches, wrong units and unreadable files. The Spark transforms are compared against the plain-Python reference parsers so the rules cannot drift apart. The gold build and the quality assertions are run on small synthetic tables, and a model test changes all data after the forecast cutoff and checks that earlier predictions do not move. Further tests check that notebook column lists match the table DDL and that the data dictionary matches the setup SQL.

CI (`.github/workflows/ci.yml`) runs on every pull request and push to `main`: ruff lint and format check, the unit tests on the oldest supported Python, and the full suite including Spark on Python 3.12 with Java 17. The assertions that run on the real tables execute on Databricks, as the last task of `daily-pipeline`.

## Decisions

Design decisions, with reasons, are in [docs/decisions.md](docs/decisions.md) (D-001 to D-027). Modelling notes are in [docs/modeling.md](docs/modeling.md).

## Roadmap

- [x] Week 0 to 1: repository, CI, Databricks, price slice (bronze, silver, idempotent MERGE)
- [x] Week 2: MET forecasts, Frost observations, `dim_location`, scheduled jobs
- [x] Week 3: reservoir levels (NVE), ENTSO-E generation, `dim_zone`
- [x] Week 4: `fct_zone_hour`, quality checks, historical backfill
- [x] Week 5: orchestration hardening, freshness alerts, `ops` schema
- [x] Week 6: dashboard, baseline models, forecast-error analysis
- [x] Week 7: hardening and documentation
- [x] Week 8: portfolio write-up and release (v1.0.0)

## Limitations

- One price zone (NO2) and three weather locations, equally weighted. Only the NO2 ENTSO-E area code is confirmed so far.
- About six weeks of prices and two weeks of forecasts, so the modelling results are preliminary. The learned models do not beat persistence yet (D-027).
- Prices come from hvakosterstrommen.no, which republishes Nord Pool prices (D-016). ENTSO-E is used for generation.
- Forecast history only exists from the day collection started.
- Free Edition limits apply (serverless compute only, daily usage quotas).

## Data attribution

Weather data from MET Norway (Frost and locationforecast), used under MET's open data terms. Day-ahead prices from hvakosterstrommen.no. Generation data from the ENTSO-E Transparency Platform and reservoir data from NVE. Please check each provider's current terms before redistributing any data, and keep the credit to the provider.
