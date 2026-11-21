"""Extract source 2, two GeoNames dump files (zipped, tab-separated UTF-8 text, no header).

cities1000.zip: every town of 1,000+ people in the world (for rule R3, nearest town).
LB.zip: every Lebanese place (for rule R4, nearest Lebanese place).
Both are saved untouched in data/raw/geonames/ and listed in data/raw/manifest.csv.
Reading their format (encoding, no header, no quoting) is the staging step's job.
"""

import io
import logging
import zipfile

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


def extract():
    """Download each file into a new folder, then let it replace data/raw/geonames/."""
    folder = new_incoming_folder("geonames")
    rows = []
    for zip_name, url in config.GEONAMES_FILES.items():
        response = polite_get(url)
        n_records = count_lines(response.content, zip_name)
        rows.append(save_raw(folder, zip_name, response, "geonames", n_records))
        log.info("GeoNames %s: %d records (%.1f MB)", zip_name, n_records, len(response.content) / 1e6)
    publish_folder(folder, "geonames")
    update_manifest("geonames", rows)
