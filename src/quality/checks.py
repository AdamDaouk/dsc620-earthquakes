"""Data tests, run on every pipeline run. Each test has a severity:

    quarantine  the rows that fail are set aside with the reason, never silently deleted
    stop        the pipeline stops before loading, because the pipeline itself is wrong
    warn        the problem is logged and the rows are kept

A quarantine test is a function that takes a staging table and returns True for the
rows that fail it. flag_invalid_rows runs a list of them and writes the reasons.
"""

import logging

import pandas as pd

from src import config
from src.transform.staging import inside_box

log = logging.getLogger(__name__)


# ------------------------------------------------- quarantine tests: earthquakes
def older_version(quakes):
    """Unique event id: when USGS sent an event twice, every version except the one
    updated last fails (the latest version is the one kept)."""
    latest_first = quakes.sort_values("updated_utc", ascending=False, kind="stable")
    return latest_first["event_id"].duplicated().reindex(quakes.index)


def missing_required(quakes):
    """Not null: an event without id, time, magnitude or position cannot be used."""
    return quakes[["event_id", "time_utc", "magnitude", "latitude", "longitude"]].isna().any(axis=1)


def not_an_earthquake(quakes):
    """Accepted values: USGS also lists quarry blasts and explosions."""
    return quakes["event_type"] != "earthquake"


def magnitude_out_of_range(quakes):
    low, high = config.MAGNITUDE_RANGE
    return quakes["magnitude"].notna() & ~quakes["magnitude"].between(low, high)


def depth_out_of_range(quakes):
    low, high = config.DEPTH_RANGE_KM
    return quakes["depth_km"].notna() & ~quakes["depth_km"].between(low, high)


def outside_region(quakes):
    """Rule R1: the epicentre must lie inside the region box."""
    has_position = quakes["latitude"].notna() & quakes["longitude"].notna()
    return has_position & ~inside_box(quakes, config.REGION)


# --------------------------------------------- quarantine tests: GeoNames places
def duplicate_geonameid(places):
    """Unique key: geonameid becomes the key of a dimension table."""
    return places["geonameid"].duplicated()


def missing_place_fields(places):
    return places[["geonameid", "name", "latitude", "longitude"]].isna().any(axis=1)


def outside_lebanon(places):
    """A Lebanese place must lie inside a box around Lebanon."""
    has_position = places["latitude"].notna() & places["longitude"].notna()
    return has_position & ~inside_box(places, config.LEBANON_BOX)


EARTHQUAKE_TESTS = [            # (reason written to the quarantine table, test)
    ("duplicate event id, older version", older_version),
    ("missing event id, time, magnitude, latitude or longitude", missing_required),
    ("event type is not earthquake", not_an_earthquake),
    (f"magnitude outside {config.MAGNITUDE_RANGE[0]} to {config.MAGNITUDE_RANGE[1]}", magnitude_out_of_range),
    (f"depth outside {config.DEPTH_RANGE_KM[0]} to {config.DEPTH_RANGE_KM[1]} km", depth_out_of_range),
    ("epicentre outside the region box (R1)", outside_region),
]
TOWN_TESTS = [
    ("duplicate geonameid", duplicate_geonameid),
    ("missing geonameid, name, latitude or longitude", missing_place_fields),
]
LEBANESE_PLACE_TESTS = TOWN_TESTS + [("place outside Lebanon", outside_lebanon)]


def flag_invalid_rows(table, tests, table_name):
    """Run quarantine tests on a staging table. Returns, for each row, the reasons of the
    tests it fails joined by '; ', or a missing value when it passes them all."""
    reasons = pd.Series("", index=table.index)
    for reason, test in tests:
        failed = test(table)
        reasons[failed] = reasons[failed] + reason + "; "
        log.info("Test (quarantine) %s: %s: %d row(s) fail", table_name, reason, failed.sum())
    reasons = reasons.str.removesuffix("; ").replace("", None)
    log.info("%s: %d of %d rows flagged for quarantine", table_name, reasons.notna().sum(), len(table))
    return reasons


def valid_rows(table):
    """The rows of a staging table that passed every quarantine test."""
    return table[table["invalid_reason"].isna()]


def build_quarantine(staged, run_time):
    """The quarantine table: every flagged row of the staging tables, with its reasons.
    staged is {staging table name: (table, name of its id column)}."""
    parts = []
    for source, (table, id_column) in staged.items():
        flagged = table[table["invalid_reason"].notna()]
        parts.append(pd.DataFrame({"source": source, "record_id": flagged[id_column].astype("str"),
                                   "reason": flagged["invalid_reason"]}))
    quarantine = pd.concat(parts, ignore_index=True)
    quarantine["run_time_utc"] = run_time
    log.info("Quarantine: %d rows set aside%s", len(quarantine),
             "" if quarantine.empty else ": " + str(quarantine["reason"].value_counts().to_dict()))
    return quarantine


# --------------------------------------------------------------- stop tests
def check_one_row_per_earthquake(before, after, join_name, key_column):
    """Stop test: a nearest-place join must keep exactly one row per earthquake, and give
    every earthquake a place. Anything else is a bug in the pipeline, so it stops."""
    problems = []
    if len(after) != len(before):
        problems.append(f"{len(before)} rows before the join, {len(after)} after")
    if after["event_id"].duplicated().any():
        problems.append("an event id appears twice")
    if after[key_column].isna().any():
        problems.append(f"{after[key_column].isna().sum()} earthquakes without a place")
    if problems:
        raise RuntimeError(f"STOP test failed after the {join_name} join: " + "; ".join(problems))
    log.info("Test (stop) one row per earthquake after the %s join: %d rows before, %d after",
             join_name, len(before), len(after))


RELATIONSHIPS = [               # (key of fact_earthquake, dimension holding it)
    ("date_key", "dim_date"),
    ("town_key", "dim_town"),
    ("lb_place_key", "dim_lebanese_place"),
    ("band_key", "dim_magnitude_band"),
]


def check_relationships(tables):
    """Stop test (relationships): every key of the fact table exists in its dimension."""
    fact = tables["fact_earthquake"]
    for key, dimension in RELATIONSHIPS:
        orphans = ~fact[key].isin(tables[dimension][key])
        if orphans.any():
            raise RuntimeError(f"STOP test failed: {orphans.sum()} fact rows have a {key} missing from {dimension}")
        log.info("Test (stop) relationships: every %s of fact_earthquake exists in %s", key, dimension)


def check_row_balance(name, entered, loaded, quarantined):
    """Stop test: every row that entered is either loaded or quarantined; none is lost."""
    if entered != loaded + quarantined:
        raise RuntimeError(f"STOP test failed, {name}: {entered} rows entered, "
                           f"but {loaded} loaded + {quarantined} quarantined")
    log.info("Test (stop) row counts %s: %d entered = %d loaded + %d quarantined",
             name, entered, loaded, quarantined)


# --------------------------------------------------------------- warn tests
def check_completeness(usgs_counts, quakes):
    """Warn test: in every year, the events received must equal the number that the USGS
    count endpoint reports for the same search. Returns the completeness table."""
    received = quakes["time_utc"].dt.year.value_counts()
    table = pd.DataFrame({"year": list(usgs_counts), "usgs_count": list(usgs_counts.values())})
    table["received"] = table["year"].map(received).fillna(0).astype(int)
    table["match"] = table["received"] == table["usgs_count"]
    for row in table[~table["match"]].itertuples():
        log.warning("Test (warn) completeness: %d: %d events received, USGS reports %d",
                    row.year, row.received, row.usgs_count)
    log.info("Test (warn) completeness: %d of %d years complete; %d events received, USGS reports %d",
             table["match"].sum(), len(table), table["received"].sum(), table["usgs_count"].sum())
    return table


def check_mag_types(quakes):
    """Warn test: every magnitude type should be one that USGS documents."""
    unknown = quakes.loc[~quakes["mag_type"].isin(config.KNOWN_MAG_TYPES), "mag_type"]
    if unknown.empty:
        log.info("Test (warn) magnitude types: all %d events have a known type", len(quakes))
    else:
        log.warning("Test (warn) magnitude types: %d events with a missing or unknown type: %s",
                    len(unknown), unknown.value_counts(dropna=False).to_dict())
