"""
DSC 620 project proposal: proof of access for Topic 3,
"Earthquakes in the Eastern Mediterranean".

For each source, this script pulls real records with code, keeps every
response untouched in data/raw/, writes a manifest (source, URL, time,
number of records) and prints the first 50 records for the proposal.

    Source 1  USGS earthquake catalogue API (GeoJSON)                  type: API
    Source 2  GeoNames cities1000.zip, every town of 1,000+ people     type: file

Run:  pip install requests pandas
      python proof_topic3.py
"""

import csv
import io
import os
import shutil
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

# ----------------------------------------------------------------- settings
RAW_DIR = Path("data") / "raw"
CONTACT = os.getenv("CONTACT_EMAIL", "your.name@lau.edu")   # your e-mail, so a source can reach you
HEADERS = {"User-Agent": f"DSC620 student project ({CONTACT})"}
PAUSE = 1                      # seconds to wait between requests (politeness)

USGS_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
REGION = {"minlatitude": 32, "maxlatitude": 43,      # a box around Lebanon,
          "minlongitude": 25, "maxlongitude": 45}    # Cyprus and Turkey
MIN_MAGNITUDE = 4
YEARS = [2023]                 # one year is enough for the proof; the pipeline will loop over more
PAGE_SIZE = 500                # USGS returns at most 20,000 events per request

GEONAMES_URL = "https://download.geonames.org/export/dump/cities1000.zip"   # one file, all countries
GEONAMES_COLUMNS = [           # the file has no header line; names from the GeoNames readme
    "geonameid", "name", "asciiname", "alternatenames", "latitude", "longitude",
    "feature_class", "feature_code", "country_code", "cc2", "admin1_code",
    "admin2_code", "admin3_code", "admin4_code", "population", "elevation",
    "dem", "timezone", "modification_date",
]

manifest = []                  # one row per raw file written
report = []                    # every printed line, saved to a text file at the end


# ------------------------------------------------------------------ helpers
def say(text=""):
    """Print a line and keep it for the printout file."""
    print(text)
    report.append(str(text))


def get(url, params=None, attempts=4):
    """GET politely: a timeout, and retries on network errors, 429 and 5xx (honours Retry-After)."""
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=60)
        except (requests.ConnectionError, requests.Timeout) as error:
            wait = 2 ** attempt
            say(f"    {type(error).__name__}, retrying in {wait}s")
            time.sleep(wait)
            continue
        if response.status_code == 429 or response.status_code >= 500:
            retry_after = response.headers.get("Retry-After", "")
            wait = int(retry_after) if retry_after.isdigit() else 2 ** attempt
            say(f"    HTTP {response.status_code}, retrying in {wait}s")
            time.sleep(wait)
            continue
        if response.status_code >= 400:          # the request itself is wrong: show why and stop
            raise RuntimeError(f"HTTP {response.status_code} for {response.url}\n{response.text[:300]}")
        return response
    raise RuntimeError(f"Gave up on {url} after {attempts} attempts")


def fresh_folder(source):
    """Empty a source's raw folder, so a re-run replaces files instead of piling them up."""
    folder = RAW_DIR / source
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    return folder


def save_raw(folder, filename, response):
    """Write the response bytes exactly as received: the raw layer stays untouched."""
    path = folder / filename
    path.write_bytes(response.content)
    return path


def add_to_manifest(source, url, path, n_records):
    manifest.append({
        "source": source,
        "url": url,
        "extracted_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "file": path.as_posix(),
        "n_records": n_records,
    })


def write_manifest(filename):
    path = RAW_DIR / filename
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(manifest[0]))
        writer.writeheader()
        writer.writerows(manifest)
    return path


# ------------------------------------------------------------------ sources
def extract_usgs():
    folder = fresh_folder("usgs")
    events = []
    for year in YEARS:
        offset, page = 1, 1                       # USGS counts offsets from 1
        while True:
            params = {
                "format": "geojson", "orderby": "time-asc",
                "starttime": f"{year}-01-01", "endtime": f"{year + 1}-01-01",
                "minmagnitude": MIN_MAGNITUDE, **REGION,
                "limit": PAGE_SIZE, "offset": offset,
            }
            response = get(USGS_URL, params)
            path = save_raw(folder, f"earthquakes_{year}_page{page:02d}.geojson", response)
            features = response.json()["features"]
            add_to_manifest("usgs", response.url, path, len(features))
            say(f"    {year}, page {page}: {len(features)} events")
            events.extend(features)
            if len(features) < PAGE_SIZE:         # a page shorter than PAGE_SIZE is the last one
                break
            offset += PAGE_SIZE
            page += 1
            time.sleep(PAUSE)
        time.sleep(PAUSE)
    if not events:
        return pd.DataFrame()
    quakes = pd.DataFrame([{
        "event_id": f["id"],
        "time_ms": f["properties"]["time"],
        "magnitude": f["properties"]["mag"],
        "mag_type": f["properties"]["magType"],
        "event_type": f["properties"]["type"],
        "place": f["properties"]["place"],
        "longitude": f["geometry"]["coordinates"][0],
        "latitude": f["geometry"]["coordinates"][1],
        "depth_km": f["geometry"]["coordinates"][2],
    } for f in events])
    quakes.insert(1, "time_utc", pd.to_datetime(quakes.pop("time_ms"), unit="ms", utc=True))
    return quakes


def extract_geonames():
    folder = fresh_folder("geonames")
    response = get(GEONAMES_URL)
    path = save_raw(folder, "cities1000.zip", response)
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        with archive.open("cities1000.txt") as text_file:
            towns = pd.read_csv(
                text_file, sep="\t", header=None, names=GEONAMES_COLUMNS,
                encoding="utf-8",
                dtype=str,               # keep codes such as "01" as text
                keep_default_na=False,   # Namibia's country code "NA" must not become a missing value
                quoting=csv.QUOTE_NONE,  # some names contain quote characters
            )
    add_to_manifest("geonames", response.url, path, len(towns))
    say(f"    cities1000.zip: {len(towns)} towns")
    return towns


# --------------------------------------------------------------------- main
def main():
    manifest.clear()
    report.clear()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")   # Turkish and Arabic names print on any terminal
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 20)
    pd.set_option("display.max_colwidth", 45)

    say(f"DSC 620, Topic 3, proof of access, run at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")

    say("\n[1/2] USGS earthquake catalogue API")
    quakes = extract_usgs()
    say(f"\nUSGS: {len(quakes)} events of magnitude {MIN_MAGNITUDE}+ in the region. First 50:")
    say(quakes.head(50).to_string(index=False))

    say("\n[2/2] GeoNames, towns of 1,000+ people")
    towns = extract_geonames()
    latitude = pd.to_numeric(towns["latitude"], errors="coerce")
    longitude = pd.to_numeric(towns["longitude"], errors="coerce")
    in_region = towns[latitude.between(REGION["minlatitude"], REGION["maxlatitude"])
                      & longitude.between(REGION["minlongitude"], REGION["maxlongitude"])].copy()
    in_region["population"] = pd.to_numeric(in_region["population"], errors="coerce")
    in_region = in_region.sort_values("population", ascending=False)
    say(f"\nGeoNames: {len(towns)} towns worldwide, {len(in_region)} inside the region. The 50 largest there:")
    say(in_region[["name", "country_code", "feature_code", "population", "latitude", "longitude"]]
        .head(50).to_string(index=False))

    summary = pd.DataFrame([
        {"source": "USGS earthquake catalogue", "type": "API", "records": len(quakes)},
        {"source": "GeoNames cities1000.zip", "type": "file", "records": len(towns)},
    ])
    summary["50 or more"] = summary["records"].ge(50).map({True: "yes", False: "NO"})
    manifest_path = write_manifest("manifest_topic3.csv")
    say("\nSummary")
    say(summary.to_string(index=False))
    say(f"\nRaw files in {RAW_DIR.as_posix()}/, manifest in {manifest_path.as_posix()}")
    Path("proof_topic3.txt").write_text("\n".join(report), encoding="utf-8")
    print("Printout saved to proof_topic3.txt")


if __name__ == "__main__":
    main()
