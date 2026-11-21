"""Unit tests for the warehouse load and the stop tests that guard it."""

import sqlite3

import pandas as pd
import pytest

from src import config
from src.load import warehouse
from src.quality import checks


def small_tables(run_time="2026-11-21T10:00:00+00:00", town_key=1):
    """A one-earthquake warehouse, built the same way as the real one."""
    towns = pd.DataFrame({"geonameid": [1], "name": ["Nurdağı"], "country_code": ["TR"],
                          "population": pd.array([40000], dtype="Int64"), "latitude": [37.18], "longitude": [36.74]})
    places = pd.DataFrame({"geonameid": [276781], "name": ["Beirut"], "feature_code": ["PPLC"],
                           "admin1_code": ["04"], "latitude": [33.89], "longitude": [35.50]})
    events = pd.DataFrame({"event_id": ["us6000jllz"], "time_utc": [pd.Timestamp("2023-02-06 01:17:34", tz="UTC")],
                           "town_key": [town_key], "lb_place_key": [276781], "band_key": [4], "magnitude": [7.8],
                           "mag_type": ["mww"], "depth_km": [10.0], "latitude": [37.23], "longitude": [37.01],
                           "distance_to_town_km": [25.0], "distance_to_lebanon_km": [390.0],
                           "near_lebanon": [False], "is_aftershock": [False],
                           "sequence_id": pd.Series([None], dtype="str")})
    quarantine = pd.DataFrame({"source": ["stg_earthquakes"], "record_id": ["us0"],
                               "reason": ["event type is not earthquake"], "run_time_utc": [run_time]})
    completeness = pd.DataFrame({"year": [2023], "usgs_count": [1], "received": [1], "match": [True]})
    return warehouse.build_tables(events, towns, places, quarantine, completeness, [2023])


@pytest.fixture
def temporary_warehouse(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "WAREHOUSE_DB", tmp_path / "warehouse.db")
    return tmp_path / "warehouse.db"


def test_loading_twice_gives_identical_tables(temporary_warehouse):
    first = warehouse.load(small_tables())
    second = warehouse.load(small_tables(run_time="2026-11-22T08:00:00+00:00"))   # a later run

    assert second == first                       # same rows, same checksums, table by table
    assert first["fact_earthquake"][0] == 1
    assert first["dim_date"][0] == 365           # every day of 2023


def test_a_failed_load_leaves_the_previous_warehouse(temporary_warehouse):
    good = warehouse.load(small_tables())

    with pytest.raises(sqlite3.IntegrityError):  # town 999 is not in dim_town: SQLite refuses it
        warehouse.load(small_tables(town_key=999))

    connection = sqlite3.connect(temporary_warehouse)
    assert warehouse.table_checksums(connection) == good    # rolled back: nothing changed
    connection.close()


def test_relationships_stop_test_catches_an_orphan_key():
    with pytest.raises(RuntimeError, match="town_key missing from dim_town"):
        checks.check_relationships(small_tables(town_key=999))


def test_row_balance_stop_test_catches_a_lost_row():
    checks.check_row_balance("ok", entered=10, loaded=8, quarantined=2)
    with pytest.raises(RuntimeError, match="10 rows entered"):
        checks.check_row_balance("lost", entered=10, loaded=8, quarantined=1)
