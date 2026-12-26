# Architecture

```mermaid
flowchart LR
    subgraph Sources
        P[hvakosterstrommen.no<br/>day-ahead prices]
        F[MET locationforecast<br/>every 3 h]
        O[MET Frost<br/>observations]
        G[ENTSO-E A75<br/>generation per type]
        R[NVE Magasinstatistikk<br/>weekly reservoir]
    end

    subgraph Bronze["Bronze (raw files in Volume, Auto Loader)"]
        B1[hvakosterstrommen_price_raw]
        B2[met_forecast_raw]
        B3[frost_observation_raw]
        B4[entsoe_generation_raw]
        B5[nve_reservoir_raw]
    end

    subgraph Silver["Silver (typed, deduplicated, UTC)"]
        S1[power_price]
        S2[met_forecast_hourly]
        S3[met_observation_hourly]
        S4[power_generation]
        S5[reservoir_weekly]
    end

    subgraph Gold
        D[dim_zone / dim_location]
        FCT[fct_zone_hour<br/>one row per zone and UTC hour]
        M[model_prediction / model_metric]
        V[v_forecast_error]
    end

    subgraph Ops
        FR[freshness_result]
        DQ[dq_result]
    end

    P --> B1 --> S1
    F --> B2 --> S2
    O --> B3 --> S3
    G --> B4 --> S4
    R --> B5 --> S5

    S1 & S2 & S3 & S4 & S5 & D --> FCT
    S2 & S3 --> V
    FCT --> M
    FCT --> DASH[AI/BI dashboard]
    M --> DASH
    V --> DASH
    FR & DQ --> DASH
    S1 & S2 & S3 & S4 & S5 --> FR
    FCT --> DQ
```

## Jobs

| Job | Schedule | What it does |
|---|---|---|
| `daily-pipeline` | daily | ingest, bronze, silver, gold `fct_zone_hour`, then quality checks as the last task |
| `forecast-collector` | every 3 h | stores every MET forecast run with its issue time (forecasts cannot be backfilled) |
| `data-monitor` | every 6 h | freshness checks, separate so it still runs when the pipeline fails |
| `model-backtest` | weekly, Monday | rolling-origin backtest of the price models, writes `gold.model_prediction` and `gold.model_metric` |

## Principles

- Raw files are immutable and one file per fetch; bronze can always be rebuilt.
- All timestamps are UTC instants. Europe/Oslo is used only to define windows and for presentation.
- Every load is an idempotent MERGE, so a re-run never duplicates rows.
- Missing data is null, never a missing row or a silent zero (exception: absent pumped storage counts as 0 MW, D-018).
- Models only see what was known at 10:00 Oslo the day before (D-022), and a test proves it.
- Decisions are recorded in `docs/decisions.md` (D-001 to D-027).
