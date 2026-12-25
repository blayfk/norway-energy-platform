## D-022: Modelling information rule
Predictions for delivery day D are made as of 10:00 Oslo on D-1. Allowed inputs: prices up to D-1, weather forecasts for D chosen by the D-002 cutoff, reservoir filling 48 hours before the target hour. A test changes all later data and asserts earlier predictions do not move.

## D-023: Baseline models and scoring
Baselines are naive_d1 (24 h earlier), naive_w1 (168 h earlier) and their mean. Learned models are ridge regressions (ridge_cal; ridge_wx with weather, trained on observed and applied to forecast weather). Rolling-origin backtest with at least 21 days of history, scored on the hours common to all models with MAE, RMSE and bias; the reference is naive_d1.

## D-024: Model job separate from the data pipeline
The backtest runs in its own weekly job (model-backtest) and writes gold.model_prediction and gold.model_metric. It is not a task in daily-pipeline, so a model failure cannot block data builds. Forecast error is analysed from gold.v_forecast_error (every stored forecast run joined to station observations).
