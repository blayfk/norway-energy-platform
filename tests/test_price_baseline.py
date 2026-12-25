import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")

from energy_platform.models.price_baseline import (
    ALL_MODELS,
    BacktestConfig,
    Ridge,
    backtest,
    build_frame,
    metrics,
)


def synthetic(days=60, seed=1, forecast_from_day=40):
    """Hourly NO2-like data: daily and weekly pattern, driven by wind and temperature."""
    rng = np.random.default_rng(seed)
    hours = pd.date_range("2026-11-01 00:00", periods=days * 24, freq="h")  # UTC
    local = hours + pd.Timedelta(hours=1)
    n = len(hours)
    wind = 6 + 3 * np.sin(np.arange(n) / 37.0) + rng.normal(0, 0.5, n)
    temp = 2 + 4 * np.sin(np.arange(n) / 80.0) + rng.normal(0, 0.5, n)
    hod = local.hour.to_numpy()
    price = (
        60
        + 15 * np.sin((hod - 6) / 24 * 2 * np.pi)
        - 4 * wind
        - 1.5 * temp
        + 8 * (local.dayofweek.to_numpy() >= 5)
        + rng.normal(0, 1.0, n)
    )
    df = pd.DataFrame(
        {
            "zone": "NO2",
            "hour_utc": hours,
            "hour_local": local,
            "date_local": local.normalize(),
            "price_eur_mwh_avg": price,
            "obs_temp_c": temp,
            "obs_wind_speed_ms": wind,
            "fcst_temp_c": temp + rng.normal(0, 0.7, n),
            "fcst_wind_speed_ms": wind + rng.normal(0, 0.8, n),
            "reservoir_fill_pct": 55.0,
        }
    )
    cut = forecast_from_day * 24
    df.loc[: cut - 1, ["fcst_temp_c", "fcst_wind_speed_ms"]] = np.nan
    return df


def test_build_frame_lags_by_timestamp_not_position():
    df = synthetic(days=10)
    gap = df.drop(index=[50]).reset_index(drop=True)  # remove one hour
    f = build_frame(gap)
    lost = df.loc[50, "hour_utc"] + pd.Timedelta(hours=24)
    assert np.isnan(f.loc[f["hour_utc"] == lost, "lag24"]).all()
    ok = f[f["hour_utc"] == df.loc[100, "hour_utc"]].iloc[0]
    assert ok["lag24"] == pytest.approx(df.loc[76, "price_eur_mwh_avg"])


def test_build_frame_validates_input():
    df = synthetic(days=3)
    with pytest.raises(ValueError):
        build_frame(df.drop(columns=["obs_temp_c"]))
    with pytest.raises(ValueError):
        build_frame(pd.concat([df, df.iloc[:1]]))


def test_ridge_recovers_linear_relationship():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(500, 3))
    y = 3 * X[:, 0] - 2 * X[:, 1] + 5
    pred = Ridge(alpha=1e-6).fit(X, y).predict(X)
    assert np.abs(pred - y).max() < 1e-4


def test_backtest_models_and_metrics_are_sensible():
    frame = build_frame(synthetic())
    pred = backtest(frame)
    assert set(pred["model"]) == set(ALL_MODELS)
    m = metrics(pred).set_index("model")
    assert m["n_hours"].nunique() == 1  # scored on common hours
    assert m.loc["ridge_cal", "mae"] < m.loc["naive_d1", "mae"]
    assert (
        m.loc["ridge_wx", "mae"] < m.loc["ridge_cal", "mae"]
    )  # weather drives the synthetic price
    assert m.loc["naive_d1", "mae_vs_baseline_pct"] == pytest.approx(0.0)


def test_weather_model_only_scored_where_forecast_exists():
    frame = build_frame(synthetic(days=60, forecast_from_day=40))
    pred = backtest(frame)
    wx_days = pred[pred["model"] == "ridge_wx"]["date_local"]
    assert wx_days.min() >= pd.Timestamp("2026-11-01") + pd.Timedelta(days=40)
    assert pred[pred["model"] == "ridge_cal"]["date_local"].min() < wx_days.min()


def test_no_lookahead_future_data_cannot_change_past_predictions():
    base = synthetic(days=60)
    cutoff_day = pd.Timestamp("2026-12-10")
    tampered = base.copy()
    future = tampered["date_local"] > cutoff_day
    tampered.loc[future, "price_eur_mwh_avg"] = 9999.0
    tampered.loc[
        future, ["obs_temp_c", "obs_wind_speed_ms", "fcst_temp_c", "fcst_wind_speed_ms"]
    ] = -99.0
    tampered.loc[future, "reservoir_fill_pct"] = 1.0

    a = backtest(build_frame(base))
    b = backtest(build_frame(tampered))
    a, b = (
        p[p["date_local"] <= cutoff_day].sort_values(["model", "hour_utc"]).reset_index(drop=True)
        for p in (a, b)
    )
    assert len(a) > 0 and len(a) == len(b)
    pd.testing.assert_frame_equal(a, b)


def test_too_little_history_gives_no_predictions():
    frame = build_frame(synthetic(days=10))
    assert backtest(frame, BacktestConfig(min_train_days=21)).empty
    assert metrics(backtest(frame, BacktestConfig(min_train_days=21))).empty
