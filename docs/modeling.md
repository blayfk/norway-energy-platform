# Modelling: baseline day-ahead price forecast

## The question
At **10:00 Oslo time on day D-1**, predict the hourly day-ahead price of every hour of day D for each zone.
That is a few hours before the auction result is known, so it is a real forecasting problem, and the numbers are comparable to what a trader or a dashboard could have known.

## Information rule (decision D-022)
A prediction for day D may only use:
- prices up to and including D-1 (they are published around 13:00 on D-2),
- weather forecasts for D chosen by the D-002 cutoff (already built into `gold.fct_zone_hour`),
- the reservoir filling as it was 48 hours before the target hour.

Anything else is leakage. `tests/test_price_baseline.py::test_no_lookahead_future_data_cannot_change_past_predictions` changes every price, weather and reservoir value after a chosen day and asserts that earlier predictions do not move.

## Models
| Model | What it does |
|---|---|
| `naive_d1` | Same time yesterday. The baseline every other model is compared with. |
| `naive_w1` | Same time last week. |
| `naive_blend` | Average of the two. |
| `ridge_cal` | Ridge regression on hour of day, weekend, price 24 h and 168 h earlier, reservoir. |
| `ridge_wx` | `ridge_cal` plus temperature and wind speed (and wind squared). Trained on **observed** weather, applied to **forecast** weather, so it can learn from the full history. Scored only on days that have a stored forecast. |

### Version 2 (after the first real run)
The first backtest (14-25 December) showed the v1 ridge models over-predicting by about 20 EUR/MWh because the price level fell from about 230 to about 130 EUR/MWh and the models were anchored on older history. `naive_d1` won because it follows the level one day late. Version 2 adds:

| Model | What it does |
|---|---|
| `level_shape` | Yesterday's mean price plus the typical deviation of this hour from its daily mean (weekday and weekend separately) over the last 28 days. No fitting. |
| `ridge_lvl` | Ridge with yesterday's mean and the 7-day mean price as extra features, fitted on a rolling 28-day window. |
| `ridge_lvl_wx` | `ridge_lvl` plus temperature and wind (trained on observed, applied to forecast). |

`ridge_cal` and `ridge_wx` are kept unchanged so the improvement can be seen in the same table.

### Version 3
On the first v2 run `level_shape` matched `naive_d1`, but the ridge models were still biased upwards (+14 to +26 EUR/MWh): a regression that predicts the price *level* shrinks towards its training average, and in a falling market that shows up as a positive bias. v3 predicts the price *relative to yesterday's mean* so the level is carried over one-for-one:

| Model | What it does |
|---|---|
| `ridge_rel` | Target is price minus yesterday's mean. Features: hour of day, weekend, yesterday's hourly deviation, last week's hourly deviation from its weekly level, reservoir. Rolling 28-day window. |
| `ridge_rel_wx` | `ridge_rel` plus temperature and wind (trained on observed, applied to forecast). |

## Backtest
Rolling origin: for each target day the models are refit on earlier days only (at least 21 days of history first). Scores use the hours where all compared models have a prediction, so they are comparable. Two scopes are stored in `scope`: `all_days` (models without weather, many days) and `forecast_days` (all models, only days with a stored forecast). Output: `gold.model_prediction` (rebuilt each run) and `gold.model_metric` (one set per run, history kept).

## Limits to state in the portfolio
- Only about 6 weeks of price history and about 2 weeks of forecast history exist. Differences between models are noisy; read them as indicative, not conclusive. The numbers improve by themselves as days are added.
- One zone (NO2), three weather locations with equal weights.
- No load, cross-border flow or gas/CO2 price inputs. Those drive much of the price and are the natural next step.
- No holiday feature yet: there is not enough history for the model to learn what a holiday does. Christmas days sit in the test window as plain outliers.
- Daylight-saving days use exact 24 h and 168 h UTC lags, so on the two clock-change days the lag is one local hour off.
