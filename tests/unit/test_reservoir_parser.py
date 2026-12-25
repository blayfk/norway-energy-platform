import json
from datetime import date, datetime, timedelta, timezone

import pytest

from energy_platform.silver.reservoir import ZONE_BY_AREA, parse_reservoir, published_at
from energy_platform.utils.time import OSLO
from tests.helpers import reservoir_record

# Records copied from the sample you saved from NVE's endpoint
NVE_SAMPLE = [
    {
        "dato_Id": "2020-11-15",
        "omrType": "EL",
        "omrnr": 1,
        "iso_aar": 2020,
        "iso_uke": 46,
        "fyllingsgrad": 0.97436064,
        "kapasitet_TWh": 6.0032635,
        "fylling_TWh": 5.849344,
        "neste_Publiseringsdato": "2020-11-25T13:00:00",
        "fyllingsgrad_forrige_uke": 0.99740624,
        "endring_fyllingsgrad": -0.0230456,
    },
    {
        "dato_Id": "2011-08-28",
        "omrType": "EL",
        "omrnr": 4,
        "iso_aar": 2011,
        "iso_uke": 34,
        "fyllingsgrad": 0.7864988,
        "kapasitet_TWh": 21.079208,
        "fylling_TWh": 16.578772,
        "neste_Publiseringsdato": "0001-01-01T00:00:00",
        "fyllingsgrad_forrige_uke": 0.7871927,
        "endring_fyllingsgrad": -0.0006939173,
    },
    {
        "dato_Id": "1998-07-05",
        "omrType": "EL",
        "omrnr": 3,
        "iso_aar": 1998,
        "iso_uke": 27,
        "fyllingsgrad": 0.7939694,
        "kapasitet_TWh": 8.920932,
        "fylling_TWh": 7.082947,
        "neste_Publiseringsdato": "0001-01-01T00:00:00",
        "fyllingsgrad_forrige_uke": 0.7338121,
        "endring_fyllingsgrad": 0.0601573,
    },
]


def test_real_sample_records_parse():
    rows = {r["zone"]: r for r in parse_reservoir(json.dumps(NVE_SAMPLE))}
    assert set(rows) == {"NO1", "NO4", "NO3"}
    no1 = rows["NO1"]
    assert no1["week_end"] == date(2020, 11, 15)  # a Sunday
    assert no1["week_start"] == date(2020, 11, 9)  # the Monday of ISO week 46
    assert (no1["iso_year"], no1["iso_week"]) == (2020, 46)
    assert no1["fill_pct"] == pytest.approx(97.436064)
    assert no1["fill_pct_prev_week"] == pytest.approx(99.740624)
    assert no1["capacity_twh"] == pytest.approx(6.0032635)
    assert no1["energy_twh"] == pytest.approx(5.849344)


def test_energy_matches_fill_level_times_capacity():
    for row in parse_reservoir(json.dumps(NVE_SAMPLE)):
        assert row["energy_twh"] == pytest.approx(
            row["fill_pct"] / 100 * row["capacity_twh"], rel=0.01
        )


def test_published_on_wednesday_at_13_oslo_time():
    # winter: Oslo is UTC+1; summer: UTC+2
    assert published_at(date(2020, 11, 15)) == datetime(2020, 11, 18, 12, tzinfo=timezone.utc)
    assert published_at(date(2011, 8, 28)) == datetime(2011, 8, 31, 11, tzinfo=timezone.utc)
    assert published_at(date(2020, 11, 15)).astimezone(OSLO).weekday() == 2  # Wednesday


def test_published_date_agrees_with_nves_next_publication_field():
    # NVE's next publication for this record is 2020-11-25 13:00, exactly 7 days after ours
    ours = published_at(date(2020, 11, 15)).astimezone(OSLO).replace(tzinfo=None)
    assert datetime(2020, 11, 25, 13, 0) - ours == timedelta(days=7)


def test_fill_above_100_percent_is_real_and_kept():
    # real NVE rows: NO1 week ending 2023-08-13 holds 6.1237583 TWh of 6.0032635 TWh capacity
    record = reservoir_record(
        "2023-08-13", 1, fraction=1.0200715, prev=0.89408594, capacity=6.0032635
    )
    row = parse_reservoir(json.dumps([record]))[0]
    assert row["fill_pct"] == pytest.approx(102.00715)
    assert row["energy_twh"] > row["capacity_twh"]


def test_other_area_types_are_ignored():
    records = [
        reservoir_record("2026-12-06", 2),
        reservoir_record("2026-12-06", 2, omr_type="VASSDRAG"),
    ]
    assert len(parse_reservoir(json.dumps(records))) == 1


def test_unknown_electricity_area_is_an_error():
    with pytest.raises(ValueError, match="area"):
        parse_reservoir(json.dumps([reservoir_record("2026-12-06", 9)]))


def test_a_date_that_is_not_the_sunday_of_its_iso_week_is_an_error():
    bad = reservoir_record("2026-12-06", 2)
    bad["dato_Id"] = "2026-12-07"  # Monday
    with pytest.raises(ValueError, match="Sunday"):
        parse_reservoir(json.dumps([bad]))
    wrong_week = reservoir_record("2026-12-06", 2)
    wrong_week["iso_uke"] = 40
    with pytest.raises(ValueError, match="Sunday"):
        parse_reservoir(json.dumps([wrong_week]))


def test_missing_fill_level_is_an_error():
    bad = reservoir_record("2026-12-06", 2)
    bad["fyllingsgrad"] = None
    with pytest.raises(ValueError, match="fill"):
        parse_reservoir(json.dumps([bad]))


def test_not_a_reservoir_document():
    with pytest.raises(ValueError):
        parse_reservoir('{"a": 1}')


def test_area_numbers_match_zones_csv():
    from pathlib import Path

    from energy_platform.gold.dim_zone import read_zones

    zones = read_zones(Path(__file__).parents[2] / "config" / "zones.csv")
    assert {r["nve_area_id"]: r["zone"] for r in zones} == ZONE_BY_AREA
