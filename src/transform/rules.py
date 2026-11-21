"""Business rules R2, R5 and R6 (docs/business_rules.md). R1 is applied at extraction and
tested in quality; R3 and R4 are the nearest-place joins of nearest.py."""

import logging

import numpy as np
import pandas as pd

from src import config
from src.transform.nearest import haversine_km

log = logging.getLogger(__name__)


def magnitude_band(magnitudes):
    """R2: the band_key of every magnitude. pd.cut puts each value in the band that runs
    from its lowest magnitude (included) to the next band's lowest (excluded)."""
    edges = [lowest for _, _, lowest in config.MAGNITUDE_BANDS] + [np.inf]
    keys = [key for key, _, _ in config.MAGNITUDE_BANDS]
    return pd.cut(magnitudes, bins=edges, labels=keys, right=False).astype(int)


def near_lebanon(distance_to_lebanon_km):
    """R5: True when the nearest Lebanese place (R4) is 100 km away or less."""
    return distance_to_lebanon_km <= config.NEAR_LEBANON_KM


def find_sequences(quakes):
    """R6: for every aftershock, the event id of its mainshock (its sequence_id); a missing
    value for every other event. An aftershock is below magnitude 7.0 and comes at most
    30 days after, and at most 100 km from, an event of magnitude 7.0 or more."""
    sequence_id = pd.Series(None, index=quakes.index, dtype="str")
    smaller = quakes["magnitude"] < config.MAINSHOCK_MAGNITUDE        # 7.0 or more: never an aftershock
    mainshocks = quakes[quakes["magnitude"] >= config.MAINSHOCK_MAGNITUDE]
    # When several mainshocks qualify, the largest wins, then the earliest:
    # so the mainshocks are taken in that order, and an event keeps the first one that claims it.
    for main in mainshocks.sort_values(["magnitude", "time_utc"], ascending=[False, True]).itertuples():
        delay = quakes["time_utc"] - main.time_utc
        in_window = (delay > pd.Timedelta(0)) & (delay <= pd.Timedelta(days=config.AFTERSHOCK_MAX_DAYS))
        close = haversine_km(main.latitude, main.longitude, quakes["latitude"], quakes["longitude"]) \
            <= config.AFTERSHOCK_MAX_KM
        claimed = in_window & close & smaller & sequence_id.isna()
        sequence_id[claimed] = main.event_id
    return sequence_id


def derive(events):
    """Add the columns of rules R2, R5 and R6 to the joined earthquakes."""
    events = events.copy()
    events["band_key"] = magnitude_band(events["magnitude"])
    events["near_lebanon"] = near_lebanon(events["distance_to_lebanon_km"])
    events["sequence_id"] = find_sequences(events)
    events["is_aftershock"] = events["sequence_id"].notna()
    return events


def log_answer(events, towns, places):
    """Log the answer to the question, region and Lebanon kept apart: the report's numbers."""
    years = events["time_utc"].dt.year
    town_names = towns.set_index("geonameid")["name"] + " (" + towns.set_index("geonameid")["country_code"] + ")"
    place_names = places.set_index("geonameid")["name"]
    mainshocks = events[events["magnitude"] >= config.MAINSHOCK_MAGNITUDE]
    sequence_sizes = events["sequence_id"].value_counts()

    log.info("Region: %d earthquakes, %d of them aftershocks (R6), %d without aftershocks",
             len(events), events["is_aftershock"].sum(), (~events["is_aftershock"]).sum())
    log.info("Region: earthquakes per magnitude band (R2): %s", events["band_key"].value_counts().sort_index().to_dict())
    log.info("Region: aftershocks per year: %s", years[events["is_aftershock"]].value_counts().sort_index().to_dict())
    for main in mainshocks.itertuples():
        log.info("Region: mainshock %s, magnitude %.1f %s on %s near %s: %d aftershocks", main.event_id,
                 main.magnitude, main.mag_type, main.time_utc.date(), town_names[main.town_key],
                 sequence_sizes.get(main.event_id, 0))
    log.info("Region: distance to the nearest town (R3): median %.1f km, largest %.1f km",
             events["distance_to_town_km"].median(), events["distance_to_town_km"].max())
    top_towns = events["town_key"].value_counts().head(10)
    log.info("Region: towns nearest to the most earthquakes: %s",
             ", ".join(f"{town_names[key]} {n}" for key, n in top_towns.items()))

    near = events[events["near_lebanon"]]
    log.info("Lebanon: %d earthquakes within %g km of a Lebanese place (R5), %d of them aftershocks",
             len(near), config.NEAR_LEBANON_KM, near["is_aftershock"].sum())
    log.info("Lebanon: per year: %s", years[events["near_lebanon"]].value_counts().sort_index().to_dict())
    top_places = near["lb_place_key"].value_counts().head(10)
    log.info("Lebanon: Lebanese places nearest to the most of them: %s",
             ", ".join(f"{place_names[key]} {n}" for key, n in top_places.items()))
