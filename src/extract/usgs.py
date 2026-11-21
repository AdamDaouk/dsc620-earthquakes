"""Extract source 1, the USGS earthquake catalogue API (GeoJSON), one year at a time.

For each year: first the count endpoint (how many events USGS has for the search), then
the query endpoint page by page (limit and offset). Every response is saved untouched in
data/raw/usgs/ and listed in data/raw/manifest.csv.
"""

import logging

from src import config
from src.extract.common import new_incoming_folder, polite_get, publish_folder, save_raw, update_manifest

log = logging.getLogger(__name__)


def search_params(year):
    """The search for one UTC calendar year: rule R1 (region box) and magnitude 4 or more.
    The count and the query endpoints receive exactly these parameters."""
    return {
        "format": "geojson",
        "starttime": f"{year}-01-01T00:00:00",
        "endtime": f"{year}-12-31T23:59:59.999",   # endtime is inclusive: stop just before next year
        "minmagnitude": config.MIN_MAGNITUDE,
        "minlatitude": config.REGION["min_lat"],
        "maxlatitude": config.REGION["max_lat"],
        "minlongitude": config.REGION["min_lon"],
        "maxlongitude": config.REGION["max_lon"],
    }


def extract_year(year, folder):
    """Save the count and every page of one year in folder; return their manifest rows."""
    params = search_params(year)
    response = polite_get(config.USGS_COUNT_URL, params)
    usgs_count = response.json()["count"]
    rows = [save_raw(folder, f"count_{year}.json", response, "usgs", usgs_count)]

    page, received = 1, 0
    while True:
        offset = 1 + (page - 1) * config.PAGE_SIZE   # USGS counts offsets from 1
        page_params = {**params, "orderby": "time-asc",   # a fixed order, so pages never overlap
                       "limit": config.PAGE_SIZE, "offset": offset}
        response = polite_get(config.USGS_QUERY_URL, page_params)
        n_events = len(response.json()["features"])
        rows.append(save_raw(folder, f"earthquakes_{year}_page{page:02d}.geojson", response, "usgs", n_events))
        received += n_events
        if n_events < config.PAGE_SIZE:              # a page that is not full is the last one
            break
        page += 1

    log.info("USGS %d: %d events received in %d page(s); USGS count: %d", year, received, page, usgs_count)
    return rows


def extract(years):
    """Download all the years into a new folder, then let it replace data/raw/usgs/."""
    folder = new_incoming_folder("usgs")
    rows = []
    for year in years:
        rows += extract_year(year, folder)
    publish_folder(folder, "usgs")
    update_manifest("usgs", rows)
    n_events = sum(row["n_records"] for row in rows if row["file"].endswith(".geojson"))
    log.info("USGS: %d events in %d raw files, saved in data/raw/usgs/", n_events, len(rows))
