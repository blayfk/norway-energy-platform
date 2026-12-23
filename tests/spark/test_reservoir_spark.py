import json

import pytest

pytest.importorskip("pyspark")

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from energy_platform.silver.reservoir import parse_reservoir
from energy_platform.silver.reservoir_spark import (
    find_bad_rows,
    latest_per_key,
    parse_reservoir_rows,
)
from tests.helpers import reservoir_record

PATH = "dbfs:/Volumes/energy/bronze/raw/nve/magasinstatistikk/2026/12/16/reservoir_{stamp}.json"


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


def _bronze(spark, *files):
    return spark.createDataFrame(files, ["value", "_source_file"])


RECORDS = [
    reservoir_record("2026-12-06", 2, 0.61, 0.63, 33.0),
    reservoir_record("2026-11-29", 2, 0.63, 0.65, 33.0),
    reservoir_record("2026-12-06", 1, 0.55, 0.56, 6.0),
    reservoir_record("2026-12-06", 9, 0.5, 0.5, 1.0, omr_type="VASSDRAG"),
]


def test_matches_the_reference_parser(spark):
    payload = json.dumps(RECORDS)
    bronze = _bronze(spark, (payload, PATH.format(stamp="20261216T140000Z")))
    parsed = parse_reservoir_rows(bronze)
    assert find_bad_rows(parsed).count() == 0
    latest = latest_per_key(parsed).withColumn(
        "published_text", F.date_format("published_at", "yyyy-MM-dd HH:mm:ss")
    )
    got = {(r.zone, str(r.week_start)): r for r in latest.collect()}
    reference = parse_reservoir(payload)
    assert len(got) == len(reference) == 3
    for ref in reference:
        row = got[(ref["zone"], str(ref["week_start"]))]
        assert str(row.week_end) == str(ref["week_end"])
        assert (row.iso_year, row.iso_week) == (ref["iso_year"], ref["iso_week"])
        assert row.fill_pct == pytest.approx(ref["fill_pct"])
        assert row.capacity_twh == pytest.approx(ref["capacity_twh"])
        assert row.fill_pct_prev_week == pytest.approx(ref["fill_pct_prev_week"])
        assert row.published_text == ref["published_at"].strftime("%Y-%m-%d %H:%M:%S")


def test_newest_file_wins_for_a_revised_week(spark):
    old = json.dumps([reservoir_record("2026-12-06", 2, 0.61)])
    new = json.dumps([reservoir_record("2026-12-06", 2, 0.60)])
    bronze = _bronze(
        spark,
        (old, PATH.format(stamp="20261216T140000Z")),
        (new, PATH.format(stamp="20261223T140000Z")),
    )
    rows = latest_per_key(parse_reservoir_rows(bronze)).collect()
    assert len(rows) == 1 and rows[0].fill_pct == pytest.approx(60.0)


def test_bad_rows_are_reported(spark):
    monday = reservoir_record("2026-12-06", 2)
    monday["dato_Id"] = "2026-12-07"
    unknown_area = reservoir_record("2026-12-06", 9)
    no_fill = dict(reservoir_record("2026-12-06", 2), fyllingsgrad=None)
    for payload in (
        json.dumps([monday]),
        json.dumps([unknown_area]),
        json.dumps([no_fill]),
        "not json",
    ):
        bronze = _bronze(spark, (payload, PATH.format(stamp="20261216T140000Z")))
        assert find_bad_rows(parse_reservoir_rows(bronze)).count() >= 1, payload
