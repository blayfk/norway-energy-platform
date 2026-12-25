import json
from datetime import date

import pytest

pyspark = pytest.importorskip("pyspark")

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from energy_platform.silver.power_price_spark import (
    find_bad_rows,
    latest_per_key,
    parse_price_rows,
)
from tests.helpers import payload_for_local_day


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder.master("local[1]")
        .appName("tests")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "1")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    yield session
    session.stop()


def _bronze(spark, tmp_path, name, payload, ingested_at):
    path = tmp_path / name
    path.write_text(payload)
    df = spark.read.option("multiLine", "true").json(str(path))
    return df.withColumn("_source_file", F.lit(f"/raw/2026/12/01/{name}")).withColumn(
        "_ingested_at", F.lit(ingested_at).cast("timestamp")
    )


@pytest.mark.parametrize(
    "day,expected", [(date(2026, 12, 1), 24), (date(2026, 3, 29), 23), (date(2026, 10, 25), 25)]
)
def test_clock_change_days_keep_every_interval(spark, tmp_path, day, expected):
    bronze = _bronze(
        spark,
        tmp_path,
        "NO2_20261210T120000Z.json",
        payload_for_local_day(day, 60),
        "2026-12-10 12:00:00",
    )
    parsed = parse_price_rows(bronze)
    assert find_bad_rows(parsed).count() == 0
    rows = latest_per_key(parsed).collect()
    assert len(rows) == expected
    assert {r.zone for r in rows} == {"NO2"}
    assert {r.resolution for r in rows} == {"PT60M"}
    assert rows[0].price_eur_mwh == pytest.approx(100.0)


def test_fifteen_minute_resolution(spark, tmp_path):
    bronze = _bronze(
        spark,
        tmp_path,
        "NO2_20261210T120000Z.json",
        payload_for_local_day(date(2026, 12, 1), 15),
        "2026-12-10 12:00:00",
    )
    rows = latest_per_key(parse_price_rows(bronze)).collect()
    assert len(rows) == 96
    assert {r.resolution for r in rows} == {"PT15M"}


def test_latest_ingestion_wins_for_the_same_interval(spark, tmp_path):
    day = date(2026, 12, 1)
    old = _bronze(
        spark,
        tmp_path,
        "NO2_20261210T100000Z.json",
        payload_for_local_day(day, 60, 0.10),
        "2026-12-10 10:00:00",
    )
    new = _bronze(
        spark,
        tmp_path,
        "NO2_20261210T120000Z.json",
        payload_for_local_day(day, 60, 0.20),
        "2026-12-10 12:00:00",
    )
    rows = latest_per_key(parse_price_rows(old.unionByName(new))).collect()
    assert len(rows) == 24
    assert all(r.price_eur_mwh == pytest.approx(200.0) for r in rows)


def test_bad_rows_are_reported(spark, tmp_path):
    items = json.loads(payload_for_local_day(date(2026, 12, 1), 60))
    items[0]["time_start"] = "not a time"
    items[1]["time_end"] = items[1]["time_start"]  # zero-length interval
    bronze = _bronze(
        spark, tmp_path, "NO2_20261210T120000Z.json", json.dumps(items), "2026-12-10 12:00:00"
    )
    assert find_bad_rows(parse_price_rows(bronze)).count() == 2


def test_zone_is_read_from_the_file_name(spark, tmp_path):
    bronze = _bronze(
        spark,
        tmp_path,
        "NO1_20261210T120000Z.json",
        payload_for_local_day(date(2026, 12, 1), 60),
        "2026-12-10 12:00:00",
    )
    zones = {r.zone for r in parse_price_rows(bronze).select("zone").distinct().collect()}
    assert zones == {"NO1"}
