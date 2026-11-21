"""Unit tests for the great-circle distance, the nearest-place join and rules R2 and R6."""

import pandas as pd
import pytest

from src.transform import nearest, rules


def test_one_degree_of_latitude_is_111_km():
    # Along a meridian, 1 degree is 2 * pi * 6371 / 360 = 111.19 km
    assert nearest.haversine_km(33.0, 35.0, 34.0, 35.0) == pytest.approx(111.19, abs=0.01)
    assert nearest.haversine_km(33.9, 35.5, 33.9, 35.5) == 0


def test_add_nearest_finds_the_closest_place_and_keeps_one_row_per_earthquake():
    quakes = pd.DataFrame({"event_id": ["near_beirut", "near_tripoli"],
                           "latitude": [33.85, 34.40], "longitude": [35.45, 35.80]})
    places = pd.DataFrame({"geonameid": [276781, 266826, 268064],          # Beirut, Tripoli, Sidon
                           "latitude": [33.893, 34.434, 33.558], "longitude": [35.502, 35.844, 35.371]})

    joined = nearest.add_nearest(quakes, places, "place_key", "distance_km")

    assert joined["place_key"].tolist() == [276781, 266826]
    assert len(joined) == len(quakes)
    assert joined["distance_km"].iloc[0] == pytest.approx(6.8, abs=0.1)


def test_magnitude_bands_include_their_lower_bound():
    magnitudes = pd.Series([4.0, 4.9, 5.0, 6.99, 7.0, 7.8])
    assert rules.magnitude_band(magnitudes).tolist() == [1, 1, 2, 3, 4, 4]


def quake(event_id, magnitude, hours_after, km_north):
    """An event at a given delay (hours) and distance (km, due north) from (37.0 N, 37.0 E)."""
    return {"event_id": event_id, "magnitude": magnitude,
            "time_utc": pd.Timestamp("2023-02-06 01:17", tz="UTC") + pd.Timedelta(hours=hours_after),
            "latitude": 37.0 + km_north / 111.19, "longitude": 37.0}


def test_aftershock_rule_window_distance_and_magnitude():
    quakes = pd.DataFrame([
        quake("main", 7.2, 0, 0),
        quake("after", 5.0, 24, 50),             # 1 day later, 50 km away: aftershock
        quake("too_late", 5.0, 33 * 24, 10),     # 33 days later (and 31 days after "big")
        quake("too_far", 5.0, 24, 150),          # 150 km away
        quake("before", 4.5, -1, 10),            # before the mainshock
        quake("big", 7.0, 48, 20),               # magnitude 7.0 or more: never an aftershock
    ])
    sequence = rules.find_sequences(quakes)
    assert sequence.tolist()[1] == "main"
    assert sequence.drop(index=1).isna().all()


def test_aftershock_of_two_mainshocks_goes_to_the_largest():
    quakes = pd.DataFrame([
        quake("first_7.1", 7.1, 0, 0),
        quake("second_7.8", 7.8, 1, 60),
        quake("near_both", 4.5, 2, 30),          # 30 km from each: the 7.8 wins
        quake("near_first", 4.5, 2, -50),        # 50 km from the first, 110 km from the second
    ])
    sequence = rules.find_sequences(quakes)
    assert sequence[2] == "second_7.8"
    assert sequence[3] == "first_7.1"
