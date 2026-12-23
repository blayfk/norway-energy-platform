"""Spark transforms: bronze Frost observation files -> silver.met_observation_hourly rows.

Bronze keeps each raw file as one text value (`value`) with its path (`_source_file`). The rules
match the unit-tested reference parser in met_observation.py, whose element and unit tables
are reused here so the two cannot drift apart.
"""

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from energy_platform.silver.met_observation import ELEMENTS, NO_SNOW_CODE, VALUE_COLUMNS

FETCHED_PATTERN = r"_(\d{8}T\d{6}Z)\.json$"
FETCHED_FORMAT = "yyyyMMdd'T'HHmmss'Z'"
NO_QUALITY = 99

OBSERVATION_SCHEMA = T.StructType(
    [
        T.StructField(
            "data",
            T.ArrayType(
                T.StructType(
                    [
                        T.StructField("sourceId", T.StringType()),
                        T.StructField("referenceTime", T.StringType()),
                        T.StructField(
                            "observations",
                            T.ArrayType(
                                T.StructType(
                                    [
                                        T.StructField("elementId", T.StringType()),
                                        T.StructField("value", T.DoubleType()),
                                        T.StructField("unit", T.StringType()),
                                        T.StructField("qualityCode", T.IntegerType()),
                                    ]
                                )
                            ),
                        ),
                    ]
                )
            ),
        )
    ]
)

KEY = ["station_id", "observed_at"]
VALUES = VALUE_COLUMNS + ["quality_code"]


def _column_for_element():
    expr = F.lit(None).cast("string")
    for element, (column, _) in ELEMENTS.items():
        expr = F.when(F.col("element_id") == element, F.lit(column)).otherwise(expr)
    return expr


def _unit_ok():
    expr = F.lit(True)
    for element, (_, units) in ELEMENTS.items():
        expr = F.when(F.col("element_id") == element, F.col("unit").isin(*sorted(units))).otherwise(
            expr
        )
    return expr


def parse_observation_readings(bronze: DataFrame) -> DataFrame:
    """One row per reading of a known element. Needs the columns value and _source_file.

    Readings of elements we do not use are dropped. Frost's "no snow" code (-1) becomes 0 cm.
    The columns unit_ok and bad_snow flag readings that must not reach silver.
    """
    base = bronze.select(
        F.to_timestamp(F.regexp_extract("_source_file", FETCHED_PATTERN, 1), FETCHED_FORMAT).alias(
            "fetched_at"
        ),
        F.from_json("value", OBSERVATION_SCHEMA).alias("doc"),
    )
    items = base.select("fetched_at", F.explode_outer("doc.data").alias("item"))
    readings = items.select(
        "fetched_at",
        F.split(F.col("item.sourceId"), ":")[0].alias("station_id"),
        F.expr("try_to_timestamp(item.referenceTime)").alias("observed_at"),
        F.explode_outer("item.observations").alias("obs"),
    ).select(
        "fetched_at",
        "station_id",
        "observed_at",
        F.col("obs.elementId").alias("element_id"),
        F.col("obs.value").alias("raw_value"),
        F.col("obs.unit").alias("unit"),
        F.col("obs.qualityCode").alias("quality"),
    )
    with_column = readings.withColumn("column", _column_for_element())
    # keep readings of known elements; keep rows with no element at all so unreadable files show up
    known = with_column.filter(F.col("column").isNotNull() | F.col("element_id").isNull())
    is_snow = F.col("column") == "snow_depth_cm"
    return (
        known.withColumn("unit_ok", F.when(F.col("column").isNotNull(), _unit_ok()).otherwise(True))
        .withColumn(
            "bad_snow", is_snow & (F.col("raw_value") < 0) & (F.col("raw_value") != NO_SNOW_CODE)
        )
        .withColumn(
            "value",
            F.when(is_snow & (F.col("raw_value") == NO_SNOW_CODE), F.lit(0.0)).otherwise(
                F.col("raw_value")
            ),
        )
        .withColumn("rank", F.coalesce(F.col("quality"), F.lit(NO_QUALITY)))
    )


def find_bad_readings(readings: DataFrame) -> DataFrame:
    """Readings that must not reach silver: no station or time, wrong unit, odd snow depth."""
    return readings.filter(
        F.col("station_id").isNull()
        | (F.col("station_id") == "")
        | F.col("observed_at").isNull()
        | ~F.col("unit_ok")
        | F.col("bad_snow")
    )


def pivot_observations(readings: DataFrame) -> DataFrame:
    """One row per station and hour. The most recently fetched file wins; within one file the
    best (lowest) quality code wins. quality_code is the worst code among the chosen readings."""
    good = readings.filter(F.col("column").isNotNull())
    window = Window.partitionBy("station_id", "observed_at", "column").orderBy(
        F.col("fetched_at").desc(), F.col("rank").asc()
    )
    best = good.withColumn("_rn", F.row_number().over(window)).filter(F.col("_rn") == 1)
    aggregates = [
        F.max(F.when(F.col("column") == column, F.col("value"))).alias(column)
        for column in VALUE_COLUMNS
    ]
    aggregates.append(
        F.max(F.when(F.col("rank") != NO_QUALITY, F.col("rank"))).alias("quality_code")
    )
    wide = best.groupBy(*KEY).agg(*aggregates)
    return wide.withColumn("quality_code", F.col("quality_code").cast("int")).select(*KEY, *VALUES)
