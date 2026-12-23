import pytest

pytest.importorskip("pyspark")

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from energy_platform.silver.met_observation import VALUE_COLUMNS, parse_observations
from energy_platform.silver.met_observation_spark import (
    find_bad_readings,
    parse_observation_readings,
    pivot_observations,
)
from tests.helpers import frost_doc, frost_obs

PATH = "dbfs:/Volumes/energy/bronze/raw/frost/observations/2026/12/01/SN47300_20261201_20261202_{stamp}.json"

FULL = [
    frost_obs("air_temperature", 6.4, "degC"),
    frost_obs("wind_speed", 11.2, "m/s"),
    frost_obs("wind_from_direction", 240, "degrees"),
    frost_obs("relative_humidity", 88, "percent"),
    frost_obs("air_pressure_at_sea_level", 1004.3, "hPa"),
    frost_obs("sum(precipitation_amount PT1H)", 0.6, "mm"),
]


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


def _wide(df):
    return df.withColumn("observed_at", F.date_format("observed_at", "yyyy-MM-dd HH:mm:ss"))


def test_matches_the_reference_parser(spark):
    doc = frost_doc(
        [
            ("SN47300", 0, FULL),
            ("SN47300", 1, FULL + [frost_obs("dew_point_temperature", 4.0, "degC")]),
            ("SN40880", 0, FULL + [frost_obs("surface_snow_thickness", -1, "cm")]),
            ("SN40880", 1, [frost_obs("air_temperature", -5.5, "degC", quality=2)]),
        ]
    )
    bronze = _bronze(spark, (doc, PATH.format(stamp="20261202T080000Z")))
    readings = parse_observation_readings(bronze)
    assert find_bad_readings(readings).count() == 0
    got = {(r.station_id, r.observed_at): r for r in _wide(pivot_observations(readings)).collect()}
    reference = parse_observations(doc)
    assert len(got) == len(reference) == 4
    for ref in reference:
        row = got[(ref["station_id"], ref["observed_at"].strftime("%Y-%m-%d %H:%M:%S"))]
        for column in VALUE_COLUMNS + ["quality_code"]:
            expected = ref[column]
            if isinstance(expected, float):
                assert getattr(row, column) == pytest.approx(expected), column
            else:
                assert getattr(row, column) == expected, column


def test_newest_fetch_wins_and_old_hours_are_kept(spark):
    older = frost_doc(
        [
            ("SN47300", 0, [frost_obs("air_temperature", 5.0, "degC")]),
            ("SN47300", 1, [frost_obs("air_temperature", 5.5, "degC")]),
        ]
    )
    newer = frost_doc([("SN47300", 1, [frost_obs("air_temperature", 7.0, "degC")])])
    bronze = _bronze(
        spark,
        (older, PATH.format(stamp="20261202T080000Z")),
        (newer, PATH.format(stamp="20261202T120000Z")),
    )
    rows = {
        r.observed_at: r.temp_c
        for r in _wide(pivot_observations(parse_observation_readings(bronze))).collect()
    }
    assert rows == {"2026-12-01 00:00:00": 5.0, "2026-12-01 01:00:00": 7.0}


def test_best_quality_wins_within_one_file(spark):
    both = [
        frost_obs("air_temperature", 9.9, "degC", quality=3),
        frost_obs("air_temperature", 6.4, "degC", quality=0),
    ]
    bronze = _bronze(
        spark, (frost_doc([("SN47300", 0, both)]), PATH.format(stamp="20261202T080000Z"))
    )
    assert pivot_observations(parse_observation_readings(bronze)).collect()[0].temp_c == 6.4


def test_wrong_units_and_odd_snow_depths_are_reported(spark):
    bad_unit = frost_doc([("SN40880", 0, [frost_obs("surface_snow_thickness", 0.12, "m")])])
    bad_snow = frost_doc([("SN40880", 0, [frost_obs("surface_snow_thickness", -2, "cm")])])
    for doc in (bad_unit, bad_snow):
        bronze = _bronze(spark, (doc, PATH.format(stamp="20261202T080000Z")))
        assert find_bad_readings(parse_observation_readings(bronze)).count() == 1


def test_unreadable_files_are_reported(spark):
    bronze = _bronze(spark, ("not json", PATH.format(stamp="20261202T080000Z")))
    assert find_bad_readings(parse_observation_readings(bronze)).count() >= 1
