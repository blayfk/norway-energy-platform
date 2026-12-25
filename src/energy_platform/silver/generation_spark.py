"""Spark transform: bronze ENTSO-E generation files -> silver.power_generation rows.

The XML is parsed by the unit-tested reference parser in generation.py, wrapped in a Python
UDF, so there is a single implementation of the rules. A file that cannot be parsed yields a
null result, which find_bad_rows reports.
"""

from pyspark import cloudpickle
from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from energy_platform.silver import generation as _generation
from energy_platform.silver.generation import parse_generation

# The UDF runs in Python workers that do not have this repository on their path. Pickling the
# parser module by value ships its code with the UDF instead of asking workers to import it.
cloudpickle.register_pickle_by_value(_generation)

ZONE_PATTERN = r"/(NO[1-5])_\d{8}T\d{6}Z\.xml$"
FETCHED_PATTERN = r"_(\d{8}T\d{6}Z)\.xml$"
FETCHED_FORMAT = "yyyyMMdd'T'HHmmss'Z'"

ROW_TYPE = T.ArrayType(
    T.StructType(
        [
            T.StructField("interval_start", T.StringType()),
            T.StructField("interval_end", T.StringType()),
            T.StructField("resolution", T.StringType()),
            T.StructField("production_type", T.StringType()),
            T.StructField("production_type_name", T.StringType()),
            T.StructField("production_group", T.StringType()),
            T.StructField("generation_mw", T.DoubleType()),
        ]
    )
)

KEY = ["zone", "interval_start", "resolution", "production_type"]
VALUES = ["interval_end", "production_type_name", "production_group", "generation_mw"]


def _parse_udf(production_types):
    def parse(value, zone):
        try:
            rows = parse_generation(value.encode("utf-8"), zone, production_types)
        except (
            ValueError,
            TypeError,
            AttributeError,
            KeyError,
        ):  # unreadable file: a bad row, not a crash
            return None
        iso = "%Y-%m-%d %H:%M:%S"
        return [
            (
                r["interval_start"].strftime(iso),
                r["interval_end"].strftime(iso),
                r["resolution"],
                r["production_type"],
                r["production_type_name"],
                r["production_group"],
                r["generation_mw"],
            )
            for r in rows
        ]

    return F.udf(parse, ROW_TYPE)


def parse_generation_rows(bronze: DataFrame, production_types) -> DataFrame:
    """One row per zone, interval and production type. Needs value and _source_file.

    Run with the session time zone set to UTC.
    """
    parse = _parse_udf(production_types)
    base = bronze.select(
        F.regexp_extract("_source_file", ZONE_PATTERN, 1).alias("zone"),
        F.to_timestamp(F.regexp_extract("_source_file", FETCHED_PATTERN, 1), FETCHED_FORMAT).alias(
            "fetched_at"
        ),
        F.explode_outer(
            parse(F.col("value"), F.regexp_extract("_source_file", ZONE_PATTERN, 1))
        ).alias("r"),
    )
    return base.select(
        "zone",
        "fetched_at",
        F.to_timestamp("r.interval_start").alias("interval_start"),
        F.to_timestamp("r.interval_end").alias("interval_end"),
        F.col("r.resolution").alias("resolution"),
        F.col("r.production_type").alias("production_type"),
        F.col("r.production_type_name").alias("production_type_name"),
        F.col("r.production_group").alias("production_group"),
        F.col("r.generation_mw").alias("generation_mw"),
    )


def find_bad_rows(parsed: DataFrame) -> DataFrame:
    """Rows that must not reach silver: unreadable or empty files, no zone, negative output."""
    return parsed.filter(
        (F.col("zone") == "")
        | F.col("interval_start").isNull()
        | F.col("production_type").isNull()
        | F.col("generation_mw").isNull()
        | (F.col("generation_mw") < 0)
    )


def latest_per_key(parsed: DataFrame) -> DataFrame:
    """One row per key: the most recently fetched file wins (ENTSO-E revises realised data)."""
    window = Window.partitionBy(*KEY).orderBy(F.col("fetched_at").desc())
    return (
        parsed.withColumn("_rn", F.row_number().over(window))
        .filter(F.col("_rn") == 1)
        .select(*KEY, *VALUES)
    )
