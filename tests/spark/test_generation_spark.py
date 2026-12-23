from pathlib import Path

import pytest

pytest.importorskip("pyspark")

from pyspark.sql import SparkSession

from energy_platform.silver.generation import load_production_types, parse_generation
from energy_platform.silver.generation_spark import (
    find_bad_rows,
    latest_per_key,
    parse_generation_rows,
)
from tests.helpers import generation_xml

TYPES = load_production_types(Path(__file__).parents[2] / "config" / "production_types.csv")
PATH = "dbfs:/Volumes/energy/bronze/raw/entsoe/generation_per_type/2026/12/14/NO2_{stamp}.xml"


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


SERIES = [
    {"psr": "B12", "points": [1000, 1100, 900]},
    {"psr": "B19", "points": [50, None, 70]},
    {"psr": "B10", "points": [80, 80, 80], "consumption": True},
]


def test_matches_the_reference_parser(spark):
    xml = generation_xml(SERIES)
    parsed = parse_generation_rows(
        _bronze(spark, (xml, PATH.format(stamp="20261215T120000Z"))), TYPES
    )
    assert find_bad_rows(parsed).count() == 0
    got = {(r.production_type, str(r.interval_start)): r for r in latest_per_key(parsed).collect()}
    reference = parse_generation(xml.encode(), "NO2", TYPES)
    assert len(got) == len(reference) == 5  # 3 hydro + 2 wind, consumption skipped
    for ref in reference:
        row = got[(ref["production_type"], ref["interval_start"].strftime("%Y-%m-%d %H:%M:%S"))]
        assert row.generation_mw == pytest.approx(ref["generation_mw"])
        assert row.production_group == ref["production_group"]
        assert row.resolution == ref["resolution"]


def test_newest_fetch_wins_for_revised_data(spark):
    old = generation_xml([{"psr": "B12", "points": [1000]}])
    new = generation_xml([{"psr": "B12", "points": [1010]}])
    bronze = _bronze(
        spark,
        (old, PATH.format(stamp="20261215T120000Z")),
        (new, PATH.format(stamp="20261216T120000Z")),
    )
    rows = latest_per_key(parse_generation_rows(bronze, TYPES)).collect()
    assert len(rows) == 1 and rows[0].generation_mw == 1010.0


def test_unreadable_and_negative_files_are_reported(spark):
    for xml in ("not xml", generation_xml([{"psr": "B12", "points": [-5]}])):
        bronze = _bronze(spark, (xml, PATH.format(stamp="20261215T120000Z")))
        assert find_bad_rows(parse_generation_rows(bronze, TYPES)).count() >= 1
