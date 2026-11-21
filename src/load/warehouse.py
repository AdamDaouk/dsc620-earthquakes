"""Load the star schema into SQLite (data/warehouse.db).

Grain of the fact table: one row per earthquake (one USGS event).

    fact_earthquake --> dim_date            date_key = YYYYMMDD of the UTC date
                    --> dim_town            town_key = GeoNames geonameid (rule R3)
                    --> dim_lebanese_place  lb_place_key = GeoNames geonameid (rule R4)
                    --> dim_magnitude_band  band_key (rule R2)
    quarantine      the rows set aside by the data tests, with the reason
    completeness    events received per year against the USGS count

Every run drops and recreates every table inside one transaction. So a second run on the
same input gives exactly the same tables (the log compares checksums with the previous
run), and a run that fails half-way rolls back and leaves the previous warehouse untouched.
"""

import hashlib
import logging
import sqlite3

import pandas as pd

from src import config

log = logging.getLogger(__name__)

# (table, CREATE statement), dimensions before the fact table that refers to them
TABLES = [
    ("dim_date", """CREATE TABLE dim_date (
        date_key     INTEGER PRIMARY KEY,           -- YYYYMMDD
        date         TEXT    NOT NULL,              -- YYYY-MM-DD, UTC
        year         INTEGER NOT NULL,
        quarter      INTEGER NOT NULL,
        month        INTEGER NOT NULL)"""),
    ("dim_town", """CREATE TABLE dim_town (
        town_key     INTEGER PRIMARY KEY,           -- GeoNames geonameid
        name         TEXT    NOT NULL,
        country_code TEXT    NOT NULL,
        population   INTEGER,                       -- missing when GeoNames has no figure
        latitude     REAL    NOT NULL,
        longitude    REAL    NOT NULL)"""),
    ("dim_lebanese_place", """CREATE TABLE dim_lebanese_place (
        lb_place_key INTEGER PRIMARY KEY,           -- GeoNames geonameid
        name         TEXT    NOT NULL,
        feature_code TEXT    NOT NULL,
        admin1_code  TEXT,                          -- governorate code, kept as text ("04")
        latitude     REAL    NOT NULL,
        longitude    REAL    NOT NULL)"""),
    ("dim_magnitude_band", """CREATE TABLE dim_magnitude_band (
        band_key      INTEGER PRIMARY KEY,          -- rule R2
        band          TEXT    NOT NULL,
        min_magnitude REAL    NOT NULL,             -- included
        max_magnitude REAL)                         -- excluded; missing for the last band"""),
    ("fact_earthquake", """CREATE TABLE fact_earthquake (
        event_id               TEXT    PRIMARY KEY, -- the grain: one earthquake
        date_key               INTEGER NOT NULL REFERENCES dim_date (date_key),
        town_key               INTEGER NOT NULL REFERENCES dim_town (town_key),
        lb_place_key           INTEGER NOT NULL REFERENCES dim_lebanese_place (lb_place_key),
        band_key               INTEGER NOT NULL REFERENCES dim_magnitude_band (band_key),
        time_utc               TEXT    NOT NULL,
        magnitude              REAL    NOT NULL,
        mag_type               TEXT,
        depth_km               REAL,
        latitude               REAL    NOT NULL,
        longitude              REAL    NOT NULL,
        distance_to_town_km    REAL    NOT NULL,    -- rule R3
        distance_to_lebanon_km REAL    NOT NULL,    -- rule R4
        near_lebanon           INTEGER NOT NULL CHECK (near_lebanon IN (0, 1)),    -- rule R5
        is_aftershock          INTEGER NOT NULL CHECK (is_aftershock IN (0, 1)),   -- rule R6
        sequence_id            TEXT)                -- rule R6: event id of the mainshock"""),
    ("quarantine", """CREATE TABLE quarantine (
        source       TEXT NOT NULL,                 -- the staging table the row comes from
        record_id    TEXT,                          -- its event id or geonameid
        reason       TEXT NOT NULL,                 -- the tests it failed
        run_time_utc TEXT NOT NULL)"""),
    ("completeness", """CREATE TABLE completeness (
        year       INTEGER PRIMARY KEY,
        usgs_count INTEGER NOT NULL,
        received   INTEGER NOT NULL,
        match      INTEGER NOT NULL CHECK (match IN (0, 1)))"""),
]

FACT_COLUMNS = ["event_id", "date_key", "town_key", "lb_place_key", "band_key", "time_utc", "magnitude",
                "mag_type", "depth_km", "latitude", "longitude", "distance_to_town_km",
                "distance_to_lebanon_km", "near_lebanon", "is_aftershock", "sequence_id"]

# What the re-run check compares: every column in key order, except the quarantine's
# run time, which records when the run happened and so is the one value meant to change.
CHECKSUM_QUERIES = {
    "dim_date": "SELECT * FROM dim_date ORDER BY date_key",
    "dim_town": "SELECT * FROM dim_town ORDER BY town_key",
    "dim_lebanese_place": "SELECT * FROM dim_lebanese_place ORDER BY lb_place_key",
    "dim_magnitude_band": "SELECT * FROM dim_magnitude_band ORDER BY band_key",
    "fact_earthquake": "SELECT * FROM fact_earthquake ORDER BY event_id",
    "quarantine": "SELECT source, record_id, reason FROM quarantine ORDER BY source, record_id, reason",
    "completeness": "SELECT * FROM completeness ORDER BY year",
}


def build_tables(events, towns, places, quarantine, completeness, years):
    """The DataFrames to load, one per warehouse table, with the warehouse's column names."""
    dates = pd.date_range(f"{years[0]}-01-01", f"{years[-1]}-12-31", freq="D")
    dim_date = pd.DataFrame({"date_key": dates.strftime("%Y%m%d").astype(int), "date": dates.strftime("%Y-%m-%d"),
                             "year": dates.year, "quarter": dates.quarter, "month": dates.month})
    dim_town = towns.rename(columns={"geonameid": "town_key"})[
        ["town_key", "name", "country_code", "population", "latitude", "longitude"]]
    dim_lebanese_place = places.rename(columns={"geonameid": "lb_place_key"})[
        ["lb_place_key", "name", "feature_code", "admin1_code", "latitude", "longitude"]]
    dim_magnitude_band = pd.DataFrame(config.MAGNITUDE_BANDS, columns=["band_key", "band", "min_magnitude"])
    dim_magnitude_band["max_magnitude"] = dim_magnitude_band["min_magnitude"].shift(-1)   # the next band's lowest
    fact = events.assign(date_key=events["time_utc"].dt.strftime("%Y%m%d").astype(int),
                         time_utc=events["time_utc"].dt.strftime("%Y-%m-%d %H:%M:%S"))[FACT_COLUMNS]
    return {"dim_date": dim_date, "dim_town": dim_town, "dim_lebanese_place": dim_lebanese_place,
            "dim_magnitude_band": dim_magnitude_band, "fact_earthquake": fact,
            "quarantine": quarantine, "completeness": completeness}


def insert_rows(connection, table, frame):
    """INSERT every row of a DataFrame whose columns are named like the table's columns.
    Values become plain Python values, and missing values become NULL."""
    columns = ", ".join(frame.columns)
    placeholders = ", ".join(["?"] * len(frame.columns))
    rows = frame.astype(object).where(frame.notna(), None).itertuples(index=False, name=None)
    connection.executemany(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", rows)


def table_checksums(connection):
    """{table: (number of rows, checksum)} for the warehouse tables that exist. The checksum
    is a SHA-256 of all the rows, read in key order: same rows, same checksum."""
    existing = {name for (name,) in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    sums = {}
    for table, query in CHECKSUM_QUERIES.items():
        if table in existing:
            rows = connection.execute(query).fetchall()
            sums[table] = (len(rows), hashlib.sha256(repr(rows).encode("utf-8")).hexdigest()[:16])
    return sums


def load(tables):
    """Rebuild the whole warehouse from the given DataFrames, in one transaction, and log
    how each table compares with the previous run."""
    config.DATA_DIR.mkdir(exist_ok=True)
    connection = sqlite3.connect(config.WAREHOUSE_DB, isolation_level=None)   # we BEGIN and COMMIT ourselves
    try:
        before = table_checksums(connection)
        connection.execute("PRAGMA foreign_keys = ON")    # SQLite refuses a fact key missing from its dimension
        connection.execute("BEGIN")
        for table, _ in reversed(TABLES):                  # the fact table first, it refers to the others
            connection.execute(f"DROP TABLE IF EXISTS {table}")
        for table, create in TABLES:
            connection.execute(create)
            insert_rows(connection, table, tables[table])
        connection.execute("COMMIT")
        after = table_checksums(connection)
    except Exception:
        if connection.in_transaction:
            connection.execute("ROLLBACK")                 # the previous warehouse stays as it was
        raise
    finally:
        connection.close()
    compare_with_previous_run(before, after)
    return after


def compare_with_previous_run(before, after):
    """Log every table's rows and checksum, and whether it changed since the previous run."""
    for table, (rows, checksum) in after.items():
        if table not in before:
            status = "new"
        elif before[table] == after[table]:
            status = "unchanged"
        else:
            status = f"CHANGED (was {before[table][0]} rows, checksum {before[table][1]})"
        log.info("Loaded %-19s %6d rows, checksum %s, %s since the previous run", table, rows, checksum, status)
    if before == after:
        log.info("Re-run check: every table is identical to the previous run")
