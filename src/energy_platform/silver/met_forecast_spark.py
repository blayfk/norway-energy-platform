"""Spark transforms: bronze MET forecast files -> silver.met_forecast_hourly rows.

Bronze keeps each raw file as one text value (`value`) with its path (`_source_file`). The rules
match the unit-tested reference parser in met_forecast.py.
"""

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

LOCATION_PATTERN = r"/([a-z0-9_]+?)_\d{8}T\d{6}Z\.json$"
FETCHED_PATTERN = r"_(\d{8}T\d{6}Z)\.json$"
FETCHED_FORMAT = "yyyyMMdd'T'HHmmss'Z'"

_DETAILS = T.StructType(
    [
        T.StructField(name, T.DoubleType())
        for name in (
            "air_pressure_at_sea_level",
            "air_temperature",
            "cloud_area_fraction",
            "relative_humidity",
            "wind_from_direction",
            "wind_speed",
        )
    ]
)
_STEP = T.StructType(
    [
        T.StructField("time", T.StringType()),
        T.StructField(
            "data",
            T.StructType(
                [
                    T.StructField("instant", T.StructType([T.StructField("details", _DETAILS)])),
                    T.StructField(
                        "next_1_hours",
                        T.StructType(
                            [
                                T.StructField(
                                    "summary",
                                    T.StructType([T.StructField("symbol_code", T.StringType())]),
                                ),
                                T.StructField(
                                    "details",
                                    T.StructType(
                                        [T.StructField("precipitation_amount", T.DoubleType())]
                                    ),
                                ),
                            ]
                        ),
                    ),
                ]
            ),
        ),
    ]
)
FORECAST_SCHEMA = T.StructType(
    [
        T.StructField(
            "properties",
            T.StructType(
                [
                    T.StructField(
                        "meta", T.StructType([T.StructField("updated_at", T.StringType())])
                    ),
                    T.StructField("timeseries", T.ArrayType(_STEP)),
                ]
            ),
        )
    ]
)

KEY = ["location_id", "issued_at", "valid_at"]
VALUES = [
    "lead_hours",
    "temp_c",
    "wind_speed_ms",
    "wind_from_deg",
    "cloud_cover_pct",
    "humidity_pct",
    "pressure_hpa",
    "precip_1h_mm",
    "symbol_code",
]


def parse_forecast_rows(bronze: DataFrame) -> DataFrame:
    """One row per forecast time step. Needs the columns value and _source_file."""
    base = bronze.select(
        F.regexp_extract("_source_file", LOCATION_PATTERN, 1).alias("location_id"),
        F.to_timestamp(F.regexp_extract("_source_file", FETCHED_PATTERN, 1), FETCHED_FORMAT).alias(
            "fetched_at"
        ),
        F.from_json("value", FORECAST_SCHEMA).alias("doc"),
    )
    steps = base.select(
        "location_id",
        "fetched_at",
        F.col("doc.properties.meta.updated_at").alias("issued_raw"),
        F.explode_outer("doc.properties.timeseries").alias("step"),
    )
    d = F.col("step.data.instant.details")
    next_1 = F.col("step.data.next_1_hours")
    rows = steps.select(
        "location_id",
        "fetched_at",
        F.expr("try_to_timestamp(issued_raw)").alias("issued_at"),
        F.expr("try_to_timestamp(step.time)").alias("valid_at"),
        d["air_temperature"].alias("temp_c"),
        d["wind_speed"].alias("wind_speed_ms"),
        d["wind_from_direction"].alias("wind_from_deg"),
        d["cloud_area_fraction"].alias("cloud_cover_pct"),
        d["relative_humidity"].alias("humidity_pct"),
        d["air_pressure_at_sea_level"].alias("pressure_hpa"),
        next_1["details"]["precipitation_amount"].alias("precip_1h_mm"),
        next_1["summary"]["symbol_code"].alias("symbol_code"),
    )
    issued_hour = F.unix_timestamp(F.date_trunc("hour", "issued_at"))
    lead = F.floor((F.unix_timestamp("valid_at") - issued_hour) / 3600).cast("int")
    return rows.withColumn("lead_hours", lead)


def find_bad_rows(parsed: DataFrame) -> DataFrame:
    """Rows that must not reach silver: unreadable files, or missing key fields."""
    return parsed.filter(
        (F.col("location_id") == "")
        | F.col("issued_at").isNull()
        | F.col("valid_at").isNull()
        | F.col("lead_hours").isNull()
    )


def latest_per_key(parsed: DataFrame) -> DataFrame:
    """One row per (location_id, issued_at, valid_at); the most recently fetched file wins."""
    window = Window.partitionBy(*KEY).orderBy(F.col("fetched_at").desc())
    return (
        parsed.withColumn("_rn", F.row_number().over(window))
        .filter(F.col("_rn") == 1)
        .select(*KEY, *VALUES)
    )
