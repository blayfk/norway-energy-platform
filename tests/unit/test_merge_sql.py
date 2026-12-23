from energy_platform.silver.merge import build_merge_sql


def test_upsert_updates_only_changed_rows():
    sql = build_merge_sql(
        "energy.silver.t", "updates", ["station_id", "observed_at"], ["temp_c", "wind_speed_ms"]
    )
    assert "MERGE INTO energy.silver.t AS t" in sql
    assert "USING updates AS s" in sql
    assert "ON t.station_id = s.station_id AND t.observed_at = s.observed_at" in sql
    assert (
        "WHEN MATCHED AND NOT (t.temp_c <=> s.temp_c AND t.wind_speed_ms <=> s.wind_speed_ms)"
        in sql
    )
    assert "temp_c = s.temp_c" in sql and "_updated_at = current_timestamp()" in sql
    assert (
        "INSERT (station_id, observed_at, temp_c, wind_speed_ms, _ingested_at, _updated_at)" in sql
    )


def test_insert_only_never_updates():
    sql = build_merge_sql(
        "energy.silver.f", "updates", ["location_id"], ["temp_c"], insert_only=True
    )
    assert "WHEN MATCHED" not in sql
    assert "WHEN NOT MATCHED THEN INSERT" in sql
