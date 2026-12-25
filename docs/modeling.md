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

## Backtest
Rolling origin: for each target day the models are refit on earlier days only (at least 21 days of history first). Scores use the hours where all models have a prediction, so they are comparable. Output: `gold.model_prediction` (rebuilt each run) and `gold.model_metric` (one set per run, history kept).

## Limits to state in the portfolio
- Only about 6 weeks of price history and about 2 weeks of forecast history exist. Differences between models are noisy; read them as indicative, not conclusive. The numbers improve by themselves as days are added.
- One zone (NO2), three weather locations with equal weights.
- No load, cross-border flow or gas/CO2 price inputs. Those drive much of the price and are the natural next step.
- Daylight-saving days use exact 24 h and 168 h UTC lags, so on the two clock-change days the lag is one local hour off.
