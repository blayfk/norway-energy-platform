"""Baseline day-ahead price models and a leak-proof rolling backtest (week 6).

Question: at 10:00 Oslo time on day D-1, how well can we predict the hourly day-ahead price
for each hour of day D? Everything a model may use must be known at that moment (D-022):

* prices up to and including day D-1 (D-1 prices are published around 13:00 on D-2),
* weather *forecasts* for day D (gold.fct_zone_hour already applies the D-002 cutoff),
* the reservoir filling as it was 48 hours before the target hour (published weekly).

Models
------
naive_d1     price at the same time yesterday (24 h earlier)
naive_w1     price at the same time last week (168 h earlier)
naive_blend  mean of naive_d1 and naive_w1
ridge_cal    ridge regression on hour of day, weekend, lag24, lag168, reservoir
ridge_wx     ridge_cal plus temperature and wind speed (and wind squared). It is trained on
             *observed* weather and applied to *forecast* weather ("perfect prognosis"),
             which lets it learn from the whole history even though forecasts only exist
             since the collector started. It is only evaluated on days that have a forecast.

Version 2 (the price level moved by more than 40 % in December and the v1 ridge models, anchored
on older history, over-predicted by 20 EUR/MWh):

level_shape  yesterday's mean price plus the typical hour-of-day deviation from the daily mean
             (weekday/weekend aware) over the last ``train_days`` days
ridge_lvl    ridge on the v1 calendar features plus yesterday's mean and the 7-day mean price,
             fitted on a rolling window of ``train_days`` days
ridge_lvl_wx ridge_lvl plus temperature and wind, as ridge_wx

Version 3 (v2 ridge models were still biased upwards on real data, because a regression that
predicts the *price level* shrinks towards its training average and a falling market makes that
visible):

ridge_rel    ridge on the price *relative to yesterday's mean* (target = price - pdm), so the level is
             carried over one-for-one and only the hourly shape and the change are learned
ridge_rel_wx ridge_rel plus temperature and wind, as ridge_wx

The backtest is rolling-origin: for each target day D the models are refit on days before D only.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

NAIVE_MODELS = ("naive_d1", "naive_w1", "naive_blend")
LEVEL_MODELS = ("level_shape",)
RIDGE_MODELS = ("ridge_cal", "ridge_wx", "ridge_lvl", "ridge_lvl_wx", "ridge_rel", "ridge_rel_wx")
WEATHER_MODELS = ("ridge_wx", "ridge_lvl_wx", "ridge_rel_wx")
ROLLING_WINDOW_MODELS = ("level_shape", "ridge_lvl", "ridge_lvl_wx", "ridge_rel", "ridge_rel_wx")
LEVEL_FEATURE_MODELS = ("ridge_lvl", "ridge_lvl_wx")
RELATIVE_MODELS = ("ridge_rel", "ridge_rel_wx")
ALL_MODELS = NAIVE_MODELS + LEVEL_MODELS + RIDGE_MODELS
BASELINE = "naive_d1"

REQUIRED_COLUMNS = (
    "zone",
    "hour_utc",
    "hour_local",
    "date_local",
    "price_eur_mwh_avg",
    "obs_temp_c",
    "obs_wind_speed_ms",
    "fcst_temp_c",
    "fcst_wind_speed_ms",
    "reservoir_fill_pct",
)


@dataclass(frozen=True)
class BacktestConfig:
    min_train_days: int = 21
    min_train_rows: int = 300
    train_days: int = 28  # rolling window for the version 2 models
    ridge_alpha: float = 10.0
    models: tuple[str, ...] = ALL_MODELS


def build_frame(fct: pd.DataFrame) -> pd.DataFrame:
    """Turn rows of gold.fct_zone_hour into a modelling frame with lagged features.

    Lags are taken by timestamp (exactly 24 h / 168 h earlier in UTC), so gaps in the data
    produce missing values instead of silently shifting rows.
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in fct.columns]
    if missing:
        raise ValueError(f"missing columns: {missing}")
    df = fct.loc[:, list(REQUIRED_COLUMNS)].copy()
    df["hour_utc"] = pd.to_datetime(df["hour_utc"], utc=True).dt.tz_localize(None)
    df["hour_local"] = pd.to_datetime(df["hour_local"])
    df["date_local"] = pd.to_datetime(df["date_local"]).dt.normalize()
    df = df.rename(columns={"price_eur_mwh_avg": "price"})
    if df.duplicated(["zone", "hour_utc"]).any():
        raise ValueError("duplicate (zone, hour_utc) rows")

    def lagged(col: str, hours: int, name: str) -> pd.DataFrame:
        part = df[["zone", "hour_utc", col]].copy()
        part["hour_utc"] = part["hour_utc"] + pd.Timedelta(hours=hours)
        return part.rename(columns={col: name})

    for col, hours, name in (
        ("price", 24, "lag24"),
        ("price", 168, "lag168"),
        ("reservoir_fill_pct", 48, "res_lag48"),
    ):
        df = df.merge(lagged(col, hours, name), on=["zone", "hour_utc"], how="left")

    daily = df.groupby(["zone", "date_local"])["price"].agg(["mean", "count"]).reset_index()
    daily["day_mean"] = daily["mean"].where(daily["count"] >= 20)
    df = df.merge(daily[["zone", "date_local", "day_mean"]], on=["zone", "date_local"], how="left")
    df["dev"] = df["price"] - df["day_mean"]

    prev = daily[["zone", "date_local", "day_mean"]].copy()
    shifted = []
    for k in range(1, 8):
        part = prev.copy()
        part["date_local"] = part["date_local"] + pd.Timedelta(days=k)
        shifted.append(part.rename(columns={"day_mean": f"m{k}"}))
    lvl = shifted[0].rename(columns={"m1": "pdm"})
    week = shifted[0].copy()
    for part in shifted[1:]:
        week = week.merge(part, on=["zone", "date_local"], how="outer")
    mcols = [f"m{k}" for k in range(1, 8)]
    week["pdm7"] = week[mcols].mean(axis=1).where(week[mcols].notna().sum(axis=1) >= 5)
    df = df.merge(lvl, on=["zone", "date_local"], how="left")
    df = df.merge(week[["zone", "date_local", "pdm7"]], on=["zone", "date_local"], how="left")

    df["hour"] = df["hour_local"].dt.hour
    df["is_weekend"] = (df["hour_local"].dt.day_of_week >= 5).astype(float)
    return df.sort_values(["zone", "hour_utc"]).reset_index(drop=True)


def _design(
    frame: pd.DataFrame, weather: str | None, level: bool = False, relative: bool = False
) -> tuple[np.ndarray, np.ndarray]:
    """Return (X, valid_mask). ``weather`` is None, ``"obs"`` (training) or ``"fcst"`` (prediction)."""
    hour_onehot = np.zeros((len(frame), 24))
    hour_onehot[np.arange(len(frame)), frame["hour"].to_numpy()] = 1.0
    if relative:
        cols = [
            frame["is_weekend"],
            frame["lag24"] - frame["pdm"],
            frame["lag168"] - frame["pdm7"],
            frame["res_lag48"],
        ]
    else:
        cols = [frame["is_weekend"], frame["lag24"], frame["lag168"], frame["res_lag48"]]
    if level and not relative:
        cols += [frame["pdm"], frame["pdm7"]]
    if weather is not None:
        temp = frame[f"{'obs' if weather == 'obs' else 'fcst'}_temp_c"]
        wind = frame[f"{'obs' if weather == 'obs' else 'fcst'}_wind_speed_ms"]
        cols += [temp, wind, wind**2]
    dense = np.column_stack([c.to_numpy(dtype=float) for c in cols])
    valid = ~np.isnan(dense).any(axis=1)
    return np.hstack([hour_onehot, dense]), valid


class Ridge:
    """Ridge regression with standardised inputs and an unpenalised intercept."""

    def __init__(self, alpha: float = 10.0):
        self.alpha = alpha

    def fit(self, x: np.ndarray, y: np.ndarray) -> Ridge:
        self.mean_ = x.mean(axis=0)
        self.scale_ = x.std(axis=0)
        self.scale_[self.scale_ == 0] = 1.0
        xs = (x - self.mean_) / self.scale_
        self.y_mean_ = float(y.mean())
        gram = xs.T @ xs + self.alpha * np.eye(xs.shape[1])
        self.coef_ = np.linalg.solve(gram, xs.T @ (y - self.y_mean_))
        return self

    def predict(self, x: np.ndarray) -> np.ndarray:
        return ((x - self.mean_) / self.scale_) @ self.coef_ + self.y_mean_


def _naive(frame: pd.DataFrame, name: str) -> pd.Series:
    if name == "naive_d1":
        return frame["lag24"]
    if name == "naive_w1":
        return frame["lag168"]
    return (frame["lag24"] + frame["lag168"]) / 2


def _level_shape(train: pd.DataFrame, target: pd.DataFrame) -> np.ndarray:
    """Yesterday's mean price plus the typical deviation of this hour from its daily mean."""
    tr = train[train["dev"].notna()]
    by_hour_type = tr.groupby(["hour", "is_weekend"])["dev"].mean()
    by_hour = tr.groupby("hour")["dev"].mean()
    keys = pd.MultiIndex.from_frame(target[["hour", "is_weekend"]])
    shape = by_hour_type.reindex(keys).to_numpy()
    fallback = target["hour"].map(by_hour).to_numpy(dtype=float)
    shape = np.where(np.isnan(shape), fallback, shape)
    return target["pdm"].to_numpy(dtype=float) + shape


def backtest(frame: pd.DataFrame, config: BacktestConfig | None = None) -> pd.DataFrame:
    """Rolling-origin predictions. One row per zone, model and target hour."""
    cfg = config or BacktestConfig()
    out = []
    for zone, zf in frame.groupby("zone", sort=True):
        zf = zf[zf["price"].notna()]
        feature_ready = zf[zf["lag24"].notna() & zf["lag168"].notna()]
        if feature_ready.empty:
            continue
        first_day = feature_ready["date_local"].min()
        for day in sorted(zf["date_local"].unique()):
            if (day - first_day).days < cfg.min_train_days:
                continue
            target = zf[zf["date_local"] == day]
            train = zf[zf["date_local"] < day]
            window = train[train["date_local"] >= day - pd.Timedelta(days=cfg.train_days)]
            for model in cfg.models:
                if model in NAIVE_MODELS:
                    pred = _naive(target, model)
                    keep = pred.notna()
                    rows, preds = target[keep], pred[keep].to_numpy()
                elif model == "level_shape":
                    if len(window) < cfg.min_train_rows:
                        continue
                    preds_all = _level_shape(window, target)
                    keep = ~np.isnan(preds_all)
                    rows, preds = target[keep], preds_all[keep]
                else:
                    weather = "fcst" if model in WEATHER_MODELS else None
                    level = model in LEVEL_FEATURE_MODELS
                    fit_on = window if model in ROLLING_WINDOW_MODELS else train
                    rel = model in RELATIVE_MODELS
                    x_tr, ok_tr = _design(fit_on, "obs" if weather else None, level, rel)
                    x_te, ok_te = _design(target, weather, level, rel)
                    if ok_tr.sum() < cfg.min_train_rows or not ok_te.any():
                        continue
                    y_tr = fit_on["price"].to_numpy()
                    if rel:
                        y_tr = y_tr - fit_on["pdm"].to_numpy()
                    reg = Ridge(cfg.ridge_alpha).fit(x_tr[ok_tr], y_tr[ok_tr])
                    rows, preds = target[ok_te], reg.predict(x_te[ok_te])
                    if rel:
                        preds = preds + rows["pdm"].to_numpy()
                if rows.empty:
                    continue
                out.append(
                    pd.DataFrame(
                        {
                            "zone": zone,
                            "model": model,
                            "hour_utc": rows["hour_utc"].to_numpy(),
                            "date_local": rows["date_local"].to_numpy(),
                            "y_true": rows["price"].to_numpy(),
                            "y_pred": preds,
                        }
                    )
                )
    cols = ["zone", "model", "hour_utc", "date_local", "y_true", "y_pred"]
    return pd.concat(out, ignore_index=True)[cols] if out else pd.DataFrame(columns=cols)


def metrics(
    pred: pd.DataFrame, common_only: bool = True, models: tuple[str, ...] | None = None
) -> pd.DataFrame:
    """MAE, RMSE and bias per zone and model.

    With ``common_only`` every model is scored on exactly the hours where all (selected) models
    have a prediction, so the numbers are comparable. ``models`` restricts the comparison. ``mae_vs_baseline_pct`` is the change in MAE
    against ``naive_d1`` (negative is better).
    """
    cols = ["zone", "model", "n_hours", "mae", "rmse", "bias", "mae_vs_baseline_pct"]
    if pred.empty:
        return pd.DataFrame(columns=cols)
    pred = pred.copy()
    if models is not None:
        pred = pred[pred["model"].isin(models)]
        if pred.empty:
            return pd.DataFrame(columns=cols)
    if common_only:
        models = pred["model"].nunique()
        counts = pred.groupby(["zone", "hour_utc"])["model"].transform("nunique")
        pred = pred[counts == models]
    pred["err"] = pred["y_pred"] - pred["y_true"]
    pred["abs_err"] = pred["err"].abs()
    pred["sq_err"] = pred["err"] ** 2
    g = pred.groupby(["zone", "model"]).agg(
        n_hours=("err", "size"),
        mae=("abs_err", "mean"),
        mse=("sq_err", "mean"),
        bias=("err", "mean"),
    )
    g["rmse"] = np.sqrt(g["mse"])
    g = g.reset_index()
    base = g[g["model"] == BASELINE].set_index("zone")["mae"]
    g["mae_vs_baseline_pct"] = [
        100 * (m - base[z]) / base[z] if z in base.index and base[z] else np.nan
        for z, m in zip(g["zone"], g["mae"], strict=True)
    ]
    return g[cols].sort_values(["zone", "mae"]).reset_index(drop=True)
