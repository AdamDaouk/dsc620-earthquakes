"""Every setting of the pipeline in one place: paths, years, sources, politeness, and the
numbers of the business rules R1 to R6 (explained in docs/business_rules.md) and of the
data tests. Changing a rule means changing one number here."""

import os
from pathlib import Path

from dotenv import load_dotenv

# ------------------------------------------------------------------ paths
ROOT = Path(__file__).resolve().parent.parent     # the repository folder
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"                         # raw layer: untouched downloads
MANIFEST_FILE = RAW_DIR / "manifest.csv"
STAGING_DB = DATA_DIR / "staging.db"               # staging layer
WAREHOUSE_DB = DATA_DIR / "warehouse.db"           # star schema, read by the dashboard
LOG_FILE = ROOT / "logs" / "pipeline.log"

# ----------------------------------------------------- the question
FIRST_YEAR = 2000
LAST_YEAR = 2025
MIN_MAGNITUDE = 4.0

# R1 Region: epicentres inside this box, in degrees (borders included)
REGION = {"min_lat": 32.0, "max_lat": 43.0, "min_lon": 25.0, "max_lon": 45.0}

# ---------------------------------------------------------- sources
USGS_QUERY_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
USGS_COUNT_URL = "https://earthquake.usgs.gov/fdsnws/event/1/count"
PAGE_SIZE = 500                                    # events per page; USGS allows up to 20,000

GEONAMES_FILES = {                                 # file name -> URL
    "cities1000.zip": "https://download.geonames.org/export/dump/cities1000.zip",
    "LB.zip": "https://download.geonames.org/export/dump/LB.zip",
}

# ------------------------------------------- politeness (e-mail from .env)
load_dotenv(ROOT / ".env")
CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", "").strip()
USER_AGENT = f"DSC620 student project ({CONTACT_EMAIL or 'contact e-mail not set'})"
PAUSE_SECONDS = 1                                  # wait after every request
TIMEOUT_SECONDS = 60
MAX_ATTEMPTS = 5                                   # 1 try + 4 retries on network errors, 429, 5xx
RETRY_BASE_SECONDS = 5                             # waits of 10, 20, 40, 80 s between attempts

# --------------------------------------------------- business rules
# R2 Magnitude band: (band_key, label, lowest magnitude). A band runs up to the next
# band's lowest magnitude, which is excluded: 4.0 <= m < 5.0 is band 1.
MAGNITUDE_BANDS = [
    (1, "4.0 to 4.9", 4.0),
    (2, "5.0 to 5.9", 5.0),
    (3, "6.0 to 6.9", 6.0),
    (4, "7.0 and above", 7.0),
]

# R3 Nearest town: great-circle (haversine) distance; candidate towns are those inside
# the region box widened by this margin, so that a quake near the edge finds its town.
EARTH_RADIUS_KM = 6371.0
TOWN_MARGIN_DEGREES = 1.0

# R4 Nearest Lebanese place: LB.zip, feature class P, without these feature codes
LEBANESE_FEATURE_CLASS = "P"
EXCLUDED_FEATURE_CODES = ("PPLQ", "PPLH", "PPLW")  # abandoned, historical, destroyed

# R5 Within 100 km of Lebanon: R4 distance at most this
NEAR_LEBANON_KM = 100.0

# R6 Aftershock: below the mainshock magnitude, at most this long after and this far
# from an event of the mainshock magnitude or more
MAINSHOCK_MAGNITUDE = 7.0
AFTERSHOCK_MAX_DAYS = 30
AFTERSHOCK_MAX_KM = 100.0

# ------------------------------------------------------- data tests
MAGNITUDE_RANGE = (4.0, 10.0)
DEPTH_RANGE_KM = (-10.0, 700.0)                    # negative depth = above sea level
LEBANON_BOX = {"min_lat": 32.9, "max_lat": 34.8, "min_lon": 35.0, "max_lon": 36.8}
# Magnitude types listed on the USGS "Magnitude Types" page, in lower case
# ("mblg" is how the catalogue writes mb_Lg for some networks)
KNOWN_MAG_TYPES = ("mww", "mwc", "mwb", "mwr", "mw", "ms", "ms_20", "mb", "mfa", "ml",
                   "md", "mb_lg", "mblg", "mlg", "mh", "mi", "mwp", "me")
