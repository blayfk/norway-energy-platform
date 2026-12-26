from datetime import datetime, timezone

import pytest

from energy_platform.ops.freshness import OK, RULES, Rule, evaluate

LAG = Rule("x", "met_observation", "observed_at", "lag", False, 12, 36)
PRICE = next(r for r in RULES if r.dataset == "prices")


def epoch(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()


def test_price_horizon_has_no_age_but_lag_rules_do():
    now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
    prices = evaluate(PRICE, "NO2", epoch("2026-12-26T23:00:00"), now)
    assert prices.status == OK and prices.age_hours is None
    lag = evaluate(LAG, None, epoch("2026-12-26T10:00:00"), now)
    assert lag.age_hours == pytest.approx(2.0)
