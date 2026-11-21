"""Unit tests for the data tests: each one must catch the bad rows it is written for."""

import pandas as pd

from src.quality import checks


def quake(**changes):
    """A valid staged earthquake; keyword arguments change some of its values."""
    row = {"event_id": "us1", "time_utc": pd.Timestamp("2023-02-06 01:17", tz="UTC"),
           "updated_utc": pd.Timestamp("2023-03-01", tz="UTC"), "magnitude": 4.5, "mag_type": "mb",
           "event_type": "earthquake", "latitude": 37.2, "longitude": 37.0, "depth_km": 10.0}
    return row | changes


def test_the_older_version_of_a_revised_event_is_flagged():
    quakes = pd.DataFrame([
        quake(event_id="us1", updated_utc=pd.Timestamp("2024-05-01", tz="UTC")),   # latest version: kept
        quake(event_id="us1", updated_utc=pd.Timestamp("2023-03-01", tz="UTC")),   # older version
        quake(event_id="us2"),
    ])
    assert checks.older_version(quakes).tolist() == [False, True, False]


def test_flag_invalid_rows_gives_every_reason():
    quakes = pd.DataFrame([
        quake(event_id="ok"),
        quake(event_id="bad1", magnitude=None, latitude=50.0),    # two problems at once
        quake(event_id="bad2", event_type="quarry blast"),
    ])

    reasons = checks.flag_invalid_rows(quakes, checks.EARTHQUAKE_TESTS, "test table")

    assert pd.isna(reasons[0])
    assert reasons[1] == ("missing event id, time, magnitude, latitude or longitude; "
                          "epicentre outside the region box (R1)")
    assert reasons[2] == "event type is not earthquake"


def test_completeness_compares_each_year_with_the_usgs_count():
    quakes = pd.DataFrame([quake(time_utc=pd.Timestamp("2022-05-01", tz="UTC")),
                           quake(time_utc=pd.Timestamp("2022-06-01", tz="UTC"))])

    table = checks.check_completeness({2022: 2, 2023: 1}, quakes)

    assert table["received"].tolist() == [2, 0]
    assert table["match"].tolist() == [True, False]     # 2023: one event missing
