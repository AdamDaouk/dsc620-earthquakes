"""Extract source 2, two GeoNames dump files (zipped, tab-separated UTF-8 text, no header).

cities1000.zip: every town of 1,000+ people in the world (for rule R3, nearest town).
LB.zip: every Lebanese place (for rule R4, nearest Lebanese place).
Both are saved untouched in data/raw/geonames/ and listed in data/raw/manifest.csv.
Reading their format (encoding, no header, no quoting) is the staging step's job.

GeoNames re-exports these files once a day. When a file is already in data/raw/, the request
says when we downloaded it (If-Modified-Since): if the file has not changed since, the server
answers 304 Not Modified without sending it again, and we keep the copy we have.
"""

import csv
import io
import logging
import shutil
import zipfile
from datetime import datetime
from email.utils import format_datetime

from src import config
from src.extract.common import new_incoming_folder, polite_get, publish_folder, save_raw, update_manifest

log = logging.getLogger(__name__)


def count_lines(zip_bytes, zip_name):
    """Count the records (one per line) of the text file inside a GeoNames zip.
    Opening the zip also proves that the download is complete and not corrupt."""
    text_name = zip_name.replace(".zip", ".txt")   # cities1000.zip holds cities1000.txt
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        with archive.open(text_name) as text_file:
            return sum(1 for _ in text_file)


def previous_download(zip_name):
    """The manifest row of the copy of zip_name already in data/raw/, or None."""
    if not (config.RAW_DIR / "geonames" / zip_name).exists() or not config.MANIFEST_FILE.exists():
        return None
    with open(config.MANIFEST_FILE, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            if row["file"] == f"geonames/{zip_name}":
                return row
    return None


def extract():
    """Download each file into a new folder (or keep our copy if it has not changed),
    then let the new folder replace data/raw/geonames/."""
    folder = new_incoming_folder("geonames")
    rows = []
    for zip_name, url in config.GEONAMES_FILES.items():
        previous = previous_download(zip_name)
        headers = {}
        if previous:                                 # send the time of our download, as an HTTP date
            downloaded = datetime.fromisoformat(previous["extracted_at_utc"])
            headers["If-Modified-Since"] = format_datetime(downloaded, usegmt=True)
        response = polite_get(url, headers=headers)
        if response.status_code == 304:              # not modified: keep our copy and its manifest row
            shutil.copy2(config.RAW_DIR / "geonames" / zip_name, folder / zip_name)
            rows.append(previous)
            log.info("GeoNames %s: not modified since our download of %s, copy kept",
                     zip_name, previous["extracted_at_utc"])
            continue
        n_records = count_lines(response.content, zip_name)
        rows.append(save_raw(folder, zip_name, response, "geonames", n_records))
        log.info("GeoNames %s: %d records (%.1f MB)", zip_name, n_records, len(response.content) / 1e6)
    publish_folder(folder, "geonames")
    update_manifest("geonames", rows)
