
# Norway energy and weather data platform

A data engineering project that joins Norwegian power prices with weather and, later, reservoir and generation data. It runs on Databricks (Python, PySpark, SQL) and answers questions such as: how well do weather and reservoir conditions explain price differences between Norway's price zones?

Current scope: price zone **NO2**, with weather from three locations. More zones can be added through configuration.

## Architecture

```mermaid
flowchart LR
  MET["MET Norway<br/>forecasts and Frost observations"] --> ING
  HVA["hvakosterstrommen.no<br/>day-ahead prices"] --> ING
  ENTSOE["ENTSO-E<br/>prices and generation (planned)"] -.-> ING
  NVE["NVE<br/>reservoir levels (planned)"] -.-> ING
  ING["Python ingestion<br/>cached, retried, raw files"] --> RAW[("Raw Volume<br/>files as fetched")]
  RAW --> BRONZE["Bronze<br/>Auto Loader, Delta"]
  BRONZE --> SILVER["Silver<br/>PySpark, UTC, deduplicated"]
  SILVER --> GOLD["Gold<br/>SQL models"]
  GOLD --> OUT["Dashboards and analysis"]
```

- **Raw files stay immutable.** Every fetch is its own timestamped file, so any layer can be rebuilt from scratch.
- **Bronze** keeps each record or file as received. **Silver** parses, types, converts to UTC and deduplicates with `MERGE`, so reruns are safe. **Gold** holds dimensions and facts keyed by price zone.
- **All timestamps are UTC internally.** Oslo time is only used for request windows and presentation.
- **Forecasts are versioned.** Every MET forecast run is stored with its issue time, which makes forecast error measurable later.

## Data sources

| Source | What | Status |
|---|---|---|
| MET Norway locationforecast | Hourly and 6-hourly forecasts for three locations | Collecting every 3 hours |
| MET Norway Frost | Hourly observations from three stations | Daily |
| hvakosterstrommen.no | Day-ahead prices per zone (Nord Pool prices) | Daily; bridge source, see D-006 |
| ENTSO-E Transparency Platform | Prices, generation, load | Planned (API timed out in early December) |
| NVE | Weekly reservoir filling | Planned |

NO2 weather locations: Utsira (SN47300, maritime wind and rain), Lista (SN42160, southern coast) and Hovden - Lundane (SN40880, inland, 841 m).

## Repository layout

```
config/         locations.csv: weather locations mapped to price zones
ingestion/      plain Python fetchers (no Spark): prices, MET forecast, Frost, station lookup
src/energy_platform/
  silver/       parsers and Spark transforms per dataset, MERGE builder
  gold/         dim_location loader
  utils/        time helpers (Oslo day windows, 23/25-hour days)
notebooks/      thin Databricks notebooks: 05-07 ingest, 10-11 bronze, 20-21 silver, 30 gold
sql/            setup DDL, data-quality checks, dashboard queries
resources/      Databricks job definitions (reference)
tests/          unit tests, Spark tests, and real API responses as fixtures
docs/           decisions.md and design notes
```

## Local setup

Requires Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows Git Bash: source .venv/Scripts/activate
python -m pip install -e ".[dev]"
ruff check . && pytest -q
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
2. In the SQL Editor, run in order: `sql/setup/00_unity_catalog.sql`, `10_silver_tables.sql`, `11_silver_weather_tables.sql`, `20_gold_tables.sql`.
3. Create two jobs (see `resources/jobs.yml`):
   - **forecast-collector**: notebook `06_ingest_met_forecast`, every 3 hours, Europe/Oslo. Parameters: `catalog`, `met_user_agent`. Forecasts cannot be fetched for past runs, so keep it running.
   - **daily-pipeline**: ingest, bronze and silver for prices and weather, plus `30_gold_dim_location`, daily at 14:30 Europe/Oslo. Parameters: `catalog`, `frost_client_id`. Keep `start` and `end` blank in the notebooks so the daily default applies.
4. Run the checks in `sql/checks/` after the first runs. Each should return no rows, except those marked "to read".

Never put credentials in a committed file. Job parameters are visible to anyone with workspace access.

## Environment notes

- Databricks Free Edition (serverless only, non-commercial use). A test on 2026-12-09 showed outbound access from a notebook to MET, Frost, ENTSO-E, NVE and GitHub.
- `silver.power_price` loads idempotently: 720 rows for NO2 in November 2026, unchanged after repeated runs.
- Clock-change days checked on real data: 29 March 2026 has 23 hourly prices and 25 October 2026 has 25.
- Frost reports snow depth -1 for "no snow", stored as 0 cm in silver.

## Testing

Real API responses are saved in `tests/fixtures/` (see its README) and the parsers are tested against them, including clock-change days, 15-minute data, duplicate fetches, wrong units and unreadable files. The Spark transforms are compared against the plain-Python reference parsers so the rules cannot drift apart. CI runs lint and the unit tests on every pull request.

## Decisions

Design decisions, with reasons, are in [docs/decisions.md](docs/decisions.md).

## Roadmap

- [x] Week 0 to 1: repository, CI, Databricks, price slice (bronze, silver, idempotent MERGE)
- [x] Week 2: MET forecasts, Frost observations, `dim_location`, scheduled jobs
- [ ] Week 3: reservoir levels (NVE), ENTSO-E retry (prices, generation), `dim_zone`
- [ ] Week 4: `fct_zone_hour`, quality assertions, historical backfill
- [ ] Week 5: orchestration hardening, freshness alerts, `ops` schema
- [ ] Week 6: dashboard, baseline model, forecast-error analysis
- [ ] Weeks 7 and 8: hardening, documentation, write-up

## Limitations

- One price zone and three weather locations so far, equally weighted.
- Prices come from a bridge source until the ENTSO-E API is reliable.
- Forecast history only exists from the day collection started.
- Free Edition limits apply (serverless compute only, daily usage quotas).

## Data attribution

Weather data from MET Norway (Frost and locationforecast), used under MET's open data terms. Day-ahead prices from hvakosterstrommen.no. Please check each provider's current terms before redistributing any data, and keep the credit to the provider.