"""Spark transforms: bronze hvakosterstrommen rows -> silver.power_price rows.

The rules match the unit-tested reference parser in power_price.py: UTC timestamps,
EUR/kWh converted to EUR/MWh, and a resolution taken from each interval.
"""

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

ZONE_PATTERN = r"/(NO[1-5])_\d{8}T\d{6}Z\.json$"
ALLOWED_MINUTES = (15, 60)


def parse_price_rows(bronze: DataFrame) -> DataFrame:
    """Typed rows with zone, UTC interval, resolution and EUR/MWh price.

    Expects the bronze columns time_start, time_end, EUR_per_kWh, _source_file and
    _ingested_at. Malformed values become nulls so find_bad_rows can report them.
    """
    start = F.expr("try_to_timestamp(CAST(time_start AS STRING))")
    end = F.expr("try_to_timestamp(CAST(time_end AS STRING))")
    return (
        bronze.withColumn("zone", F.regexp_extract("_source_file", ZONE_PATTERN, 1))
        .withColumn("interval_start", start)
        .withColumn("interval_end", end)
        .withColumn(
            "minutes",
            ((F.unix_timestamp("interval_end") - F.unix_timestamp("interval_start")) / 60).cast(
                "int"
            ),
        )
        .withColumn(
            "resolution", F.concat(F.lit("PT"), F.col("minutes").cast("string"), F.lit("M"))
        )
        .withColumn("price_eur_mwh", F.round(F.col("EUR_per_kWh").cast("double") * 1000, 3))
        .select(
            "zone",
            "interval_start",
            "interval_end",
            "minutes",
            "resolution",
            "price_eur_mwh",
            "_ingested_at",
            "_source_file",
        )
    )


def find_bad_rows(parsed: DataFrame) -> DataFrame:
    """Rows that must not reach silver: no zone, unparseable times, odd interval, no price."""
    return parsed.filter(
        (F.col("zone") == "")
        | F.col("interval_start").isNull()
        | F.col("interval_end").isNull()
        | F.col("price_eur_mwh").isNull()
        | ~F.coalesce(F.col("minutes").isin(*ALLOWED_MINUTES), F.lit(False))
    )


def latest_per_key(parsed: DataFrame) -> DataFrame:
    """One row per (zone, interval_start, resolution): the most recently ingested one."""
    window = Window.partitionBy("zone", "interval_start", "resolution").orderBy(
        F.col("_ingested_at").desc(), F.col("_source_file").desc()
    )
    return (
        parsed.withColumn("_rn", F.row_number().over(window))
        .filter(F.col("_rn") == 1)
        .drop("_rn", "minutes", "_ingested_at", "_source_file")
    )
