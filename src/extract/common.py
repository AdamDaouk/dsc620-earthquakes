"""Helpers shared by the two extractors: a polite HTTP GET, the raw layer and its manifest.

The raw layer (data/raw/) keeps every response exactly as received, one folder per source.
A new download goes into data/raw/<source>.incoming/ and replaces data/raw/<source>/ only
once it is complete. So a re-run replaces files instead of adding to them, and a run that
fails half-way (no network during a demo) leaves the previous files untouched.
"""

import csv
import hashlib
import logging
import shutil
import time
from datetime import datetime, timezone

import requests

from src import config

log = logging.getLogger(__name__)

MANIFEST_COLUMNS = ["source", "file", "url", "extracted_at_utc", "n_records", "n_bytes", "sha256"]


def polite_get(url, params=None, headers=None):
    """GET with an honest User-Agent, a timeout and a pause after every request.
    Retries network errors, 429 (too many requests) and 5xx (server errors)."""
    headers = {"User-Agent": config.USER_AGENT, **(headers or {})}
    for attempt in range(1, config.MAX_ATTEMPTS + 1):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=config.TIMEOUT_SECONDS)
        except (requests.ConnectionError, requests.Timeout) as error:
            wait_before_retry(attempt, f"{type(error).__name__} for {url}")
            continue
        if response.status_code == 429 or response.status_code >= 500:
            wait_before_retry(attempt, f"HTTP {response.status_code} for {url}",
                              response.headers.get("Retry-After", ""))
            continue
        if response.status_code >= 400:           # our request is wrong: retrying will not help
            raise RuntimeError(f"HTTP {response.status_code} for {response.url}\n{response.text[:300]}")
        time.sleep(config.PAUSE_SECONDS)          # politeness: never send requests back to back
        return response
    raise RuntimeError(f"Gave up on {url} after {config.MAX_ATTEMPTS} attempts")


def wait_before_retry(attempt, problem, retry_after=""):
    """Log the problem, then wait as long as the server asks (Retry-After, in seconds),
    or else 10, 20, 40, 80 seconds: a struggling server gets time to recover.
    There is no wait after the last attempt."""
    wait = int(retry_after) if retry_after.isdigit() else config.RETRY_BASE_SECONDS * 2 ** attempt
    if attempt == config.MAX_ATTEMPTS:
        log.warning("%s (attempt %d of %d), giving up", problem, attempt, config.MAX_ATTEMPTS)
        return
    log.warning("%s (attempt %d of %d), retrying in %d s", problem, attempt, config.MAX_ATTEMPTS, wait)
    time.sleep(wait)


def new_incoming_folder(source):
    """Return an empty folder data/raw/<source>.incoming/ to download into."""
    folder = config.RAW_DIR / f"{source}.incoming"
    if folder.exists():
        shutil.rmtree(folder)                     # leftovers of a run that failed
    folder.mkdir(parents=True)
    return folder


def publish_folder(incoming, source):
    """Replace data/raw/<source>/ with the complete new download."""
    final = config.RAW_DIR / source
    if final.exists():
        shutil.rmtree(final)
    incoming.rename(final)


def save_raw(folder, filename, response, source, n_records):
    """Write the response bytes exactly as received, and return the file's manifest row."""
    content = response.content
    (folder / filename).write_bytes(content)
    return {
        "source": source,
        "file": f"{source}/{filename}",           # where the file lives once published
        "url": response.url,                      # the full URL, query parameters included
        "extracted_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "n_records": n_records,
        "n_bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),   # lets anyone check the file was never edited
    }


def update_manifest(source, rows, path=None):
    """Write data/raw/manifest.csv: this source's new rows replace its old rows,
    and the other source's rows are kept."""
    path = path or config.MANIFEST_FILE
    kept = []
    if path.exists():
        with open(path, newline="", encoding="utf-8") as file:
            kept = [row for row in csv.DictReader(file) if row["source"] != source]
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=MANIFEST_COLUMNS)
        writer.writeheader()
        writer.writerows(kept + rows)
