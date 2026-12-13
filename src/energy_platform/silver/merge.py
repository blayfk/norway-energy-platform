"""Build MERGE statements for silver tables, so the SQL is generated and testable."""


def build_merge_sql(target, source, keys, values, insert_only=False):
    """MERGE `source` into `target` on `keys`.

    New rows are inserted with _ingested_at and _updated_at set to now. Existing rows are
    updated only when a value column actually differs (null-safe), which also refreshes
    _updated_at. With insert_only=True, existing rows are never touched.
    """
    on = " AND ".join(f"t.{key} = s.{key}" for key in keys)
    columns = list(keys) + list(values)
    insert_columns = ", ".join(columns + ["_ingested_at", "_updated_at"])
    insert_values = ", ".join([f"s.{c}" for c in columns] + ["current_timestamp()"] * 2)
    sql = f"MERGE INTO {target} AS t\nUSING {source} AS s\n  ON {on}\n"
    if values and not insert_only:
        unchanged = " AND ".join(f"t.{v} <=> s.{v}" for v in values)
        sets = ",\n    ".join(f"{v} = s.{v}" for v in values)
        sql += (
            f"WHEN MATCHED AND NOT ({unchanged})\n"
            f"  THEN UPDATE SET\n    {sets},\n    _updated_at = current_timestamp()\n"
        )
    sql += f"WHEN NOT MATCHED THEN INSERT ({insert_columns})\n  VALUES ({insert_values})"
    return sql
