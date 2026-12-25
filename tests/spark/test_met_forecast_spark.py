import pytest

pytest.importorskip("pyspark")

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from energy_platform.silver.met_forecast import parse_forecast
from energy_platform.silver.met_forecast_spark import (
    VALUES,
    find_bad_rows,
    latest_per_key,
    parse_forecast_rows,
)
from tests.helpers import forecast_doc

PATH = "dbfs:/Volumes/energy/bronze/raw/met/locationforecast/2026/12/12/no2_utsira_{stamp}.json"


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


def _as_text(df):
    return df.withColumn("issued_at", F.date_format("issued_at", "yyyy-MM-dd HH:mm:ss")).withColumn(
        "valid_at", F.date_format("valid_at", "yyyy-MM-dd HH:mm:ss")
    )


def test_matches_the_reference_parser(spark):
    doc = forecast_doc()
    bronze = _bronze(spark, (doc, PATH.format(stamp="20261212T150000Z")))
    spark_rows = {
        r.valid_at: r for r in _as_text(latest_per_key(parse_forecast_rows(bronze))).collect()
    }
    reference = parse_forecast(doc, "no2_utsira")
    assert len(spark_rows) == len(reference) == 4
    for ref in reference:
        got = spark_rows[ref["valid_at"].strftime("%Y-%m-%d %H:%M:%S")]
        assert got.location_id == "no2_utsira"
        assert got.issued_at == ref["issued_at"].strftime("%Y-%m-%d %H:%M:%S")
        for column in VALUES:
            expected = ref[column]
            if isinstance(expected, float):
                assert getattr(got, column) == pytest.approx(expected)
            else:
                assert getattr(got, column) == expected, column


def test_a_refetched_run_does_not_create_duplicates(spark):
    doc = forecast_doc()
    bronze = _bronze(
        spark,
        (doc, PATH.format(stamp="20261212T150000Z")),
        (doc, PATH.format(stamp="20261212T180000Z")),
    )
    assert latest_per_key(parse_forecast_rows(bronze)).count() == 4


def test_a_new_forecast_run_adds_rows_and_keeps_the_old_run(spark):
    old = forecast_doc("2026-12-12T14:30:45Z", temp=6.1)
    new = forecast_doc("2026-12-12T17:30:12Z", temp=5.0)
    bronze = _bronze(
        spark,
        (old, PATH.format(stamp="20261212T150000Z")),
        (new, PATH.format(stamp="20261212T180000Z")),
    )
    rows = latest_per_key(parse_forecast_rows(bronze))
    assert rows.count() == 8
    assert rows.select("issued_at").distinct().count() == 2


def test_unreadable_files_are_reported(spark):
    bronze = _bronze(spark, ("not json at all", PATH.format(stamp="20261212T150000Z")))
    assert find_bad_rows(parse_forecast_rows(bronze)).count() >= 1
    good = _bronze(spark, (forecast_doc(), PATH.format(stamp="20261212T150000Z")))
    assert find_bad_rows(parse_forecast_rows(good)).count() == 0
