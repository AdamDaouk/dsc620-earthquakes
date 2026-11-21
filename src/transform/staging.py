"""Profile and stage: turn the raw files into one typed staging table per source file.

    stg_earthquakes      every USGS record received, one row each
    stg_towns            cities1000 towns inside the region box plus a margin (R3 candidates)
    stg_lebanese_places  LB.zip populated places, without the R4 exclusions

Staging renames, casts types, standardizes text and turns placeholders into missing values.
It never deletes an invalid row: the quarantine tests (src/quality/checks.py) flag it in an
invalid_reason column. The tables are written to data/staging.db for inspection.
"""

import csv
import json
import logging
import sqlite3
import zipfile

import pandas as pd

from src import config

log = logging.getLogger(__name__)

# The GeoNames files have no header line; these names come from the GeoNames readme
GEONAMES_COLUMNS = [
    "geonameid", "name", "asciiname", "alternatenames", "latitude", "longitude",
    "feature_class", "feature_code", "country_code", "cc2", "admin1_code",
    "admin2_code", "admin3_code", "admin4_code", "population", "elevation",
    "dem", "timezone", "modification_date",
]


# ------------------------------------------------------------------ helpers
def clean_text(values):
    """Strip spaces; an empty string is a placeholder, so it becomes a missing value."""
    return values.astype("str").str.strip().replace("", None)


def inside_box(table, box, margin=0.0):
    """True for the rows whose latitude and longitude lie inside the box (borders
    included), widened by margin degrees on every side."""
    return (table["latitude"].between(box["min_lat"] - margin, box["max_lat"] + margin)
            & table["longitude"].between(box["min_lon"] - margin, box["max_lon"] + margin))


def count_values(column):
    """'mb 3517, mww 812, ...' for the log, most frequent first."""
    return ", ".join(f"{value} {n}" for value, n in column.value_counts(dropna=False).items())


# --------------------------------------------------------------------- USGS
def read_usgs_features(years):
    """Every GeoJSON feature of the requested years, flattened, with its raw file name."""
    folder = config.RAW_DIR / "usgs"
    records = []
    for year in years:
        pages = sorted(folder.glob(f"earthquakes_{year}_page*.geojson"))
        if not pages:
            raise FileNotFoundError(f"No raw USGS file for {year} in {folder}: run without --skip-extract")
        for page in pages:
            features = json.loads(page.read_text(encoding="utf-8"))["features"]
            records += [flatten_feature(feature, page.name) for feature in features]
    return records


def flatten_feature(feature, raw_file):
    """One GeoJSON feature -> one flat record. Values stay as received: casting comes later."""
    properties = feature.get("properties") or {}
    coordinates = (feature.get("geometry") or {}).get("coordinates") or []
    # GeoJSON order is longitude, latitude, depth; a missing value becomes None
    longitude, latitude, depth = (list(coordinates) + [None, None, None])[:3]
    return {"id": feature.get("id"), "time": properties.get("time"), "updated": properties.get("updated"),
            "mag": properties.get("mag"), "magType": properties.get("magType"), "type": properties.get("type"),
            "place": properties.get("place"), "longitude": longitude, "latitude": latitude, "depth": depth,
            "raw_file": raw_file}


def read_usgs_counts(years):
    """{year: number of events that the USGS count endpoint reported}."""
    folder = config.RAW_DIR / "usgs"
    return {year: json.loads((folder / f"count_{year}.json").read_text(encoding="utf-8"))["count"]
            for year in years}


def to_utc(milliseconds):
    """USGS times are milliseconds since 1 January 1970, in UTC."""
    return pd.to_datetime(pd.to_numeric(milliseconds, errors="coerce"), unit="ms", utc=True)


def stage_earthquakes(years):
    """stg_earthquakes: one row per USGS record received, renamed and typed."""
    raw = pd.DataFrame(read_usgs_features(years))
    if raw.empty:
        raise ValueError(f"No USGS event at all in {years[0]}-{years[-1]}: nothing to stage")
    quakes = pd.DataFrame({
        "event_id": clean_text(raw["id"]),
        "time_utc": to_utc(raw["time"]),
        "updated_utc": to_utc(raw["updated"]),
        "magnitude": pd.to_numeric(raw["mag"], errors="coerce"),
        "mag_type": clean_text(raw["magType"]).str.lower(),     # "Mww" and "mww" are the same type
        "event_type": clean_text(raw["type"]).str.lower(),
        "place": clean_text(raw["place"]),                      # kept for reference only (see profile)
        "latitude": pd.to_numeric(raw["latitude"], errors="coerce"),
        "longitude": pd.to_numeric(raw["longitude"], errors="coerce"),
        "depth_km": pd.to_numeric(raw["depth"], errors="coerce"),
        "raw_file": raw["raw_file"],                            # lineage: where the row came from
    })
    log.info("stg_earthquakes: %d rows from %d raw files", len(quakes), quakes["raw_file"].nunique())
    return quakes


def profile_earthquakes(quakes):
    """Log what the USGS data looks like: the numbers quoted in the report."""
    log.info("Profile: %d events, %d distinct event ids; magnitude %.1f to %.1f; depth %.1f to %.1f km",
             len(quakes), quakes["event_id"].nunique(), quakes["magnitude"].min(), quakes["magnitude"].max(),
             quakes["depth_km"].min(), quakes["depth_km"].max())
    log.info("Profile: events per year: %s", quakes["time_utc"].dt.year.value_counts().sort_index().to_dict())
    log.info("Profile: events per magnitude type: %s", count_values(quakes["mag_type"]))
    log.info("Profile: %d events at exactly 10 km depth, the depth USGS often fixes when it is unknown",
             (quakes["depth_km"] == 10.0).sum())
    log.info("Profile: events per event type: %s", count_values(quakes["event_type"]))
    lost = quakes["place"].str.contains("?", regex=False, na=False)
    log.info("Profile: %d place strings lost letters to '?' (for example '%s'), so town names come "
             "from GeoNames", lost.sum(), quakes.loc[lost, "place"].iloc[0] if lost.any() else "")
    missing = quakes.isna().sum()
    log.info("Profile: missing values: %s", missing[missing > 0].to_dict() or "none")


# ----------------------------------------------------------------- GeoNames
def read_geonames(zip_path):
    """Read the text file inside a GeoNames zip: tab-separated UTF-8 with no header line.
    Every value is read as text, so codes such as "01" keep their zero; Namibia's country
    code "NA" is not taken for a missing value; quote characters in names stay letters."""
    with zipfile.ZipFile(zip_path) as archive:
        with archive.open(zip_path.name.replace(".zip", ".txt")) as text_file:
            return pd.read_csv(text_file, sep="\t", header=None, names=GEONAMES_COLUMNS, encoding="utf-8",
                               dtype=str, keep_default_na=False, quoting=csv.QUOTE_NONE)


def type_geonames(raw):
    """Keep and cast the columns we use. GeoNames writes 0 for an unknown population,
    so 0 becomes a missing value."""
    population = pd.to_numeric(raw["population"], errors="coerce")
    return pd.DataFrame({
        "geonameid": pd.to_numeric(raw["geonameid"], errors="coerce").astype("Int64"),
        "name": clean_text(raw["name"]),
        "country_code": clean_text(raw["country_code"]),
        "feature_class": clean_text(raw["feature_class"]),
        "feature_code": clean_text(raw["feature_code"]),
        "admin1_code": clean_text(raw["admin1_code"]),
        "population": population.where(population > 0).astype("Int64"),
        "latitude": pd.to_numeric(raw["latitude"], errors="coerce"),
        "longitude": pd.to_numeric(raw["longitude"], errors="coerce"),
    })


def stage_towns():
    """stg_towns: cities1000 towns inside the region box widened by the R3 margin."""
    towns = type_geonames(read_geonames(config.RAW_DIR / "geonames" / "cities1000.zip"))
    in_box = inside_box(towns, config.REGION)
    in_scope = inside_box(towns, config.REGION, config.TOWN_MARGIN_DEGREES)
    log.info("cities1000: %d towns in the world, %d inside the region box, %d inside the box + %g degree "
             "margin (kept: the R3 candidates)", len(towns), in_box.sum(), in_scope.sum(), config.TOWN_MARGIN_DEGREES)
    log.info("cities1000: %d Lebanese towns inside the box (towns of 1,000+ people on record)",
             (in_box & (towns["country_code"] == "LB")).sum())
    return towns[in_scope].reset_index(drop=True)


def stage_lebanese_places():
    """stg_lebanese_places: LB.zip places of feature class P, without the R4 exclusions."""
    places = type_geonames(read_geonames(config.RAW_DIR / "geonames" / "LB.zip"))
    populated = places[places["feature_class"] == config.LEBANESE_FEATURE_CLASS]
    excluded = populated["feature_code"].isin(config.EXCLUDED_FEATURE_CODES)
    kept = populated[~excluded]
    log.info("LB.zip: %d places of every kind, %d populated places (class P), %d of them with a population figure",
             len(places), len(populated), populated["population"].notna().sum())
    log.info("LB.zip: R4 removes %d abandoned, historical or destroyed places (%s); %d kept, %d with a population figure",
             excluded.sum(), count_values(populated.loc[excluded, "feature_code"]) or "none",
             len(kept), kept["population"].notna().sum())
    return kept.reset_index(drop=True)


# ------------------------------------------------------------------- output
def save_staging(tables):
    """Write the staging tables to data/staging.db, replacing the previous ones.
    SQLite has no datetime type, so times are written as text (UTC)."""
    config.DATA_DIR.mkdir(exist_ok=True)
    connection = sqlite3.connect(config.STAGING_DB)
    try:
        for name, table in tables.items():
            table = table.copy()
            for column in table.select_dtypes(include="datetimetz").columns:
                table[column] = table[column].dt.strftime("%Y-%m-%d %H:%M:%S.%f")
            table.to_sql(name, connection, if_exists="replace", index=False)
            log.info("Saved %s in data/staging.db: %d rows", name, len(table))
    finally:
        connection.close()
