"""Spark transforms: bronze NVE reservoir files -> silver.reservoir_weekly rows.

Bronze keeps each raw file (a JSON array) as one text value. The rules match the unit-tested
reference parser in reservoir.py.
"""

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

FETCHED_PATTERN = r"_(\d{8}T\d{6}Z)\.json$"
FETCHED_FORMAT = "yyyyMMdd'T'HHmmss'Z'"

RECORD_SCHEMA = T.ArrayType(
    T.StructType(
        [
            T.StructField("dato_Id", T.StringType()),
            T.StructField("omrType", T.StringType()),
            T.StructField("omrnr", T.IntegerType()),
            T.StructField("iso_aar", T.IntegerType()),
            T.StructField("iso_uke", T.IntegerType()),
            T.StructField("fyllingsgrad", T.DoubleType()),
            T.StructField("kapasitet_TWh", T.DoubleType()),
            T.StructField("fylling_TWh", T.DoubleType()),
            T.StructField("fyllingsgrad_forrige_uke", T.DoubleType()),
        ]
    )
)

KEY = ["zone", "week_start"]
VALUES = [
    "week_end",
    "iso_year",
    "iso_week",
    "fill_pct",
    "capacity_twh",
    "energy_twh",
    "fill_pct_prev_week",
    "published_at",
]


def parse_reservoir_rows(bronze: DataFrame) -> DataFrame:
    """One row per electricity area and week. Needs the columns value and _source_file.

    Run with the session time zone set to UTC.
    """
    base = bronze.select(
        F.to_timestamp(F.regexp_extract("_source_file", FETCHED_PATTERN, 1), FETCHED_FORMAT).alias(
            "fetched_at"
        ),
        F.from_json("value", RECORD_SCHEMA).alias("records"),
    )
    records = base.select("fetched_at", F.explode_outer("records").alias("r"))
    # Unreadable files give one null record, which find_bad_rows reports
    electricity = records.filter((F.col("r.omrType") == "EL") | F.col("r.omrType").isNull())
    area = F.col("r.omrnr")
    rows = electricity.select(
        "fetched_at",
        F.when(area.between(1, 5), F.concat(F.lit("NO"), area.cast("string"))).alias("zone"),
        F.expr("try_cast(substring(r.dato_Id, 1, 10) AS DATE)").alias("week_end"),
        F.col("r.iso_aar").alias("iso_year"),
        F.col("r.iso_uke").alias("iso_week"),
        F.round(F.col("r.fyllingsgrad") * 100, 6).alias("fill_pct"),
        F.col("r.kapasitet_TWh").alias("capacity_twh"),
        F.col("r.fylling_TWh").alias("energy_twh"),
        F.round(F.col("r.fyllingsgrad_forrige_uke") * 100, 6).alias("fill_pct_prev_week"),
    )
    published_local = F.concat(F.date_add("week_end", 3).cast("string"), F.lit(" 13:00:00")).cast(
        "timestamp"
    )
    return rows.withColumn("week_start", F.date_sub("week_end", 6)).withColumn(
        "published_at", F.to_utc_timestamp(published_local, "Europe/Oslo")
    )


def find_bad_rows(parsed: DataFrame) -> DataFrame:
    """Rows that must not reach silver: unknown area, unreadable week, or no fill level."""
    sunday = F.dayofweek("week_end") == 1  # Spark: Sunday is 1
    iso_year = F.expr("extract(YEAROFWEEK FROM week_end)")
    return parsed.filter(
        F.col("zone").isNull()
        | F.col("week_end").isNull()
        | F.col("fill_pct").isNull()
        | ~F.coalesce(sunday, F.lit(False))
        | ~F.coalesce(
            (F.weekofyear("week_end") == F.col("iso_week")) & (iso_year == F.col("iso_year")),
            F.lit(False),
        )
    )


def latest_per_key(parsed: DataFrame) -> DataFrame:
    """One row per (zone, week_start): the most recently fetched file wins."""
    window = Window.partitionBy(*KEY).orderBy(F.col("fetched_at").desc())
    return (
        parsed.withColumn("_rn", F.row_number().over(window))
        .filter(F.col("_rn") == 1)
        .select(*KEY, *VALUES)
    )
