"""Unit tests for the extraction: no network, the server's answers are faked."""

import argparse
import csv
import json
from types import SimpleNamespace

import pytest
import requests

import run_pipeline
from src import config
from src.extract import common, geonames, usgs


def fake_response(status_code=200, body="{}", headers=None):
    """Just enough of a requests.Response for our code."""
    return SimpleNamespace(status_code=status_code, headers=headers or {}, url="https://example.org/test",
                           content=body.encode(), text=body, json=lambda: json.loads(body))


def test_polite_get_waits_as_long_as_the_server_asks(monkeypatch):
    answers = [fake_response(429, headers={"Retry-After": "7"}), fake_response(200, '{"count": 3}')]
    monkeypatch.setattr(common.requests, "get", lambda *args, **kwargs: answers.pop(0))
    waits = []
    monkeypatch.setattr(common.time, "sleep", waits.append)

    response = common.polite_get("https://example.org/test")

    assert response.json() == {"count": 3}
    assert waits == [7, config.PAUSE_SECONDS]     # Retry-After, then the polite pause


def test_polite_get_waits_longer_after_each_network_error(monkeypatch):
    answers = [requests.ConnectionError("reset"), requests.ConnectionError("reset"), fake_response(200, "{}")]

    def fake_get(*args, **kwargs):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(common.requests, "get", fake_get)
    waits = []
    monkeypatch.setattr(common.time, "sleep", waits.append)

    common.polite_get("https://example.org/test")

    assert waits == [10, 20, config.PAUSE_SECONDS]     # 10 s, 20 s, then the polite pause


def test_polite_get_does_not_retry_a_bad_request(monkeypatch):
    calls = []

    def fake_get(*args, **kwargs):
        calls.append(1)
        return fake_response(400, "unknown parameter")

    monkeypatch.setattr(common.requests, "get", fake_get)
    monkeypatch.setattr(common.time, "sleep", lambda seconds: None)

    with pytest.raises(RuntimeError, match="HTTP 400"):
        common.polite_get("https://example.org/test")
    assert len(calls) == 1                        # a 4xx is our mistake: no retry


def test_extract_year_pages_until_a_page_is_not_full(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "PAGE_SIZE", 2)
    offsets = []

    def fake_get(url, params=None):
        if url == config.USGS_COUNT_URL:
            return fake_response(body='{"count": 3}')
        offsets.append(params["offset"])
        n_events = 2 if params["offset"] == 1 else 1       # 3 events: a full page, then 1
        return fake_response(body=json.dumps({"features": [{}] * n_events}))

    monkeypatch.setattr(usgs, "polite_get", fake_get)
    rows = usgs.extract_year(2023, tmp_path)

    assert offsets == [1, 3]                      # USGS offsets start at 1
    assert [row["n_records"] for row in rows] == [3, 2, 1]
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "count_2023.json", "earthquakes_2023_page01.geojson", "earthquakes_2023_page02.geojson"]


def test_publish_folder_replaces_the_previous_download(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    (tmp_path / "usgs").mkdir()
    (tmp_path / "usgs" / "earthquakes_2023_page03.geojson").write_text("old")   # from an older run

    incoming = common.new_incoming_folder("usgs")
    (incoming / "earthquakes_2023_page01.geojson").write_text("new")
    common.publish_folder(incoming, "usgs")

    assert [path.name for path in (tmp_path / "usgs").iterdir()] == ["earthquakes_2023_page01.geojson"]
    assert not incoming.exists()


def test_update_manifest_replaces_only_the_rows_of_one_source(tmp_path):
    path = tmp_path / "manifest.csv"

    def row(source, file):
        return {column: "" for column in common.MANIFEST_COLUMNS} | {"source": source, "file": file}

    common.update_manifest("geonames", [row("geonames", "geonames/LB.zip")], path)
    common.update_manifest("usgs", [row("usgs", "usgs/count_2023.json")], path)
    common.update_manifest("usgs", [row("usgs", "usgs/count_2023.json")], path)    # a re-run

    with open(path, newline="", encoding="utf-8") as file:
        files = [line["file"] for line in csv.DictReader(file)]
    assert files == ["geonames/LB.zip", "usgs/count_2023.json"]


def test_geonames_keeps_its_copy_when_the_file_has_not_changed(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    monkeypatch.setattr(config, "MANIFEST_FILE", tmp_path / "manifest.csv")
    monkeypatch.setattr(config, "GEONAMES_FILES", {"LB.zip": "https://example.org/LB.zip"})
    (tmp_path / "geonames").mkdir()
    (tmp_path / "geonames" / "LB.zip").write_bytes(b"our copy")
    row = {column: "" for column in common.MANIFEST_COLUMNS} | {
        "source": "geonames", "file": "geonames/LB.zip", "extracted_at_utc": "2026-11-21T16:55:05+00:00",
        "n_records": "24746"}
    common.update_manifest("geonames", [row])
    headers_sent = []

    def fake_get(url, params=None, headers=None):
        headers_sent.append(headers)
        return fake_response(304, "")                  # 304 Not Modified: no file in the answer

    monkeypatch.setattr(geonames, "polite_get", fake_get)
    geonames.extract()

    assert headers_sent == [{"If-Modified-Since": "Sat, 21 Nov 2026 16:55:05 GMT"}]
    assert (tmp_path / "geonames" / "LB.zip").read_bytes() == b"our copy"
    with open(tmp_path / "manifest.csv", newline="", encoding="utf-8") as file:
        assert [line["n_records"] for line in csv.DictReader(file)] == ["24746"]


def test_parse_years():
    assert run_pipeline.parse_years("2023") == [2023]
    assert run_pipeline.parse_years("2019-2021") == [2019, 2020, 2021]
    with pytest.raises(argparse.ArgumentTypeError):
        run_pipeline.parse_years("1990-2000")     # outside the question's years
