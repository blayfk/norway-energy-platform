from datetime import datetime, timedelta, timezone

from energy_platform.analysis.pumped_storage import (
    b10_intervals,
    classify,
    expected_intervals,
)


def series(psr, direction, points, curve="A01"):
    pts = "".join(
        f"<Point><position>{p}</position><quantity>{q}</quantity></Point>" for p, q in points
    )
    return f"""
    <TimeSeries>
      <mRID>1</mRID>
      <businessType>A01</businessType>
      <objectAggregation>A08</objectAggregation>
      <{direction}BiddingZone_Domain.mRID codingScheme="A01">10YNO-2--------T</{direction}BiddingZone_Domain.mRID>
      <curveType>{curve}</curveType>
      <MktPSRType><psrType>{psr}</psrType></MktPSRType>
      <Period>
        <timeInterval><start>2026-11-23T23:00Z</start><end>2026-11-24T01:00Z</end></timeInterval>
        <resolution>PT15M</resolution>
        {pts}
      </Period>
    </TimeSeries>"""


def document(*parts):
    return (
        '<GL_MarketDocument xmlns="urn:iec62325.351:tc57wg16:451-6:generationloaddocument:3:0">'
        + "".join(parts)
        + "</GL_MarketDocument>"
    )


START = datetime(2026, 11, 23, 23, 0, tzinfo=timezone.utc)
EXPECTED = expected_intervals(START, START + timedelta(hours=2), timedelta(minutes=15))


def test_pumping_intervals_are_the_ones_without_generation():
    xml = document(
        series("B10", "in", [(1, 5), (2, 4), (3, 3)]),
        series("B10", "out", [(5, 40), (6, 41), (7, 42)]),
        series("B12", "in", [(i, 900) for i in range(1, 9)]),  # other types are ignored
    )
    found = b10_intervals(xml)
    assert len(found.generation) == 3 and len(found.consumption) == 3
    assert found.curve_types == {"A01"} and found.resolutions == {"PT15M"}
    result = classify(found, EXPECTED)
    assert result == {"generation_only": 3, "consumption_only": 3, "both": 0, "neither": 2}


def test_positions_become_utc_intervals_and_both_is_counted():
    xml = document(
        series("B10", "in", [(1, 5), (2, 4)]),
        series("B10", "out", [(2, 7)]),
    )
    found = b10_intervals(xml)
    assert START in found.generation
    assert START + timedelta(minutes=15) in found.consumption
    assert classify(found, EXPECTED)["both"] == 1


def test_no_b10_series_means_nothing_found():
    found = b10_intervals(document(series("B12", "in", [(1, 1)])))
    assert not found.generation and not found.consumption
    assert found.window_start is None
    assert classify(found, EXPECTED)["neither"] == len(EXPECTED)
