"""Nearest place by great-circle distance: rules R3 (nearest town) and R4 (nearest Lebanese place).

The distance between two points on the Earth is computed with the haversine formula, on a
sphere of radius 6,371 km. For every earthquake we compute its distance to every candidate
place (numpy does a whole block of earthquakes at once) and keep the smallest.
"""

import numpy as np

from src import config

BLOCK_SIZE = 500    # earthquakes per block: 500 x 6,000 towns = 3 million distances in memory


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in km between points given in degrees. Works on single numbers
    and on numpy arrays or pandas columns (a column of points against a row of places)."""
    lat1, lon1, lat2, lon2 = np.radians(lat1), np.radians(lon1), np.radians(lat2), np.radians(lon2)
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * config.EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


def nearest(quakes, places):
    """For each earthquake: the geonameid of the nearest place and the distance to it in km."""
    place_lat = places["latitude"].to_numpy()[None, :]      # one row of places
    place_lon = places["longitude"].to_numpy()[None, :]
    place_ids = places["geonameid"].to_numpy()
    keys, distances = [], []
    for start in range(0, len(quakes), BLOCK_SIZE):
        block = quakes.iloc[start:start + BLOCK_SIZE]
        km = haversine_km(block["latitude"].to_numpy()[:, None], block["longitude"].to_numpy()[:, None],
                          place_lat, place_lon)              # a matrix: one row per earthquake
        keys.append(place_ids[km.argmin(axis=1)])           # the closest place of each row
        distances.append(km.min(axis=1))
    return np.concatenate(keys), np.concatenate(distances)


def add_nearest(quakes, places, key_column, distance_column):
    """Join every earthquake to its nearest place: returns a copy of quakes with the place's
    geonameid in key_column and the distance in km (rounded to 0.1 km) in distance_column."""
    keys, distances = nearest(quakes, places)
    joined = quakes.copy()
    joined[key_column] = keys
    joined[distance_column] = distances.round(1)
    return joined
