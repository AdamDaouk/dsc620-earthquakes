"""Unit tests for staging, on small fake raw files written in a temporary folder."""

import json
import zipfile

import pandas as pd

from src import config
from src.transform import staging


def geonames_row(geonameid, name, country_code, admin1_code="", population="0"):
    """One line of a GeoNames file as a list of 19 text values (the other columns empty)."""
    row = dict.fromkeys(staging.GEONAMES_COLUMNS, "")
    row.update(geonameid=geonameid, name=name, country_code=country_code, admin1_code=admin1_code,
               population=population, latitude="33.9", longitude="35.5", feature_class="P", feature_code="PPL")
    return [row[column] for column in staging.GEONAMES_COLUMNS]


def test_stage_earthquakes_renames_casts_and_cleans(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    (tmp_path / "usgs").mkdir()
    feature = {"id": "us6000jllz",
               "properties": {"time": 1675646254342, "updated": 1700000000000, "mag": "7.8",
                              "magType": " Mww", "type": "earthquake", "place": ""},
               "geometry": {"coordinates": [37.0143, 37.2256, 10.0]}}
    (tmp_path / "usgs" / "earthquakes_2023_page01.geojson").write_text(json.dumps({"features": [feature]}))

    row = staging.stage_earthquakes([2023]).iloc[0]

    assert row["time_utc"] == pd.Timestamp("2023-02-06 01:17:34.342", tz="UTC")   # milliseconds, UTC
    assert row["magnitude"] == 7.8                 # the text "7.8" is cast to a number
    assert row["mag_type"] == "mww"                # stripped and in lower case
    assert pd.isna(row["place"])                   # an empty string becomes a missing value
    assert (row["longitude"], row["latitude"], row["depth_km"]) == (37.0143, 37.2256, 10.0)
    assert row["raw_file"] == "earthquakes_2023_page01.geojson"


def test_read_geonames_keeps_codes_and_quotes_as_text(tmp_path):
    path = tmp_path / "cities1000.zip"
    lines = [geonames_row("3352136", "Windhoek", "NA", admin1_code="21"),
             geonames_row("276781", '"Ain Ebel', "LB", admin1_code="04")]
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("cities1000.txt", "".join("\t".join(line) + "\n" for line in lines))

    raw = staging.read_geonames(path)

    assert len(raw) == 2
    assert list(raw["country_code"]) == ["NA", "LB"]   # Namibia's code is not a missing value
    assert list(raw["admin1_code"]) == ["21", "04"]    # the leading zero survives
    assert raw["name"].iloc[1] == '"Ain Ebel'          # a quote is a letter, not a delimiter


def test_population_zero_means_unknown():
    raw = pd.DataFrame([geonames_row("1", "Small place", "LB", population="0"),
                        geonames_row("2", "Big town", "LB", population="1500")],
                       columns=staging.GEONAMES_COLUMNS)

    population = staging.type_geonames(raw)["population"]

    assert population.isna().tolist() == [True, False]
    assert population.iloc[1] == 1500
