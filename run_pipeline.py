"""Run the whole pipeline with one command:   python run_pipeline.py

Options:
  --years 2023  or  --years 2019-2023   limit the run to some years (default: 2000-2025)
  --skip-extract                        rebuild from the files already in data/raw/,
                                        without the network (a safety net for the live demo)

Everything is logged to the console and appended to logs/pipeline.log.
"""

import argparse
import logging
import sys
import time
from datetime import datetime, timezone

from src import config
from src.extract import geonames, usgs
from src.load import warehouse
from src.quality import checks
from src.transform import nearest, rules, staging

log = logging.getLogger("pipeline")


def parse_years(text):
    """'2023' -> [2023];  '2019-2021' -> [2019, 2020, 2021]."""
    first, _, last = text.partition("-")
    first, last = int(first), int(last or first)
    if not config.FIRST_YEAR <= first <= last <= config.LAST_YEAR:
        raise argparse.ArgumentTypeError(f"years must lie within {config.FIRST_YEAR}-{config.LAST_YEAR}")
    return list(range(first, last + 1))


def parse_args():
    parser = argparse.ArgumentParser(description="Earthquakes around Lebanon, Cyprus and Turkey: the pipeline.")
    parser.add_argument("--years", type=parse_years, default=parse_years(f"{config.FIRST_YEAR}-{config.LAST_YEAR}"),
                        help="one year (2023) or a range (2019-2023); default: all years")
    parser.add_argument("--skip-extract", action="store_true",
                        help="use the files already in data/raw/ (no network)")
    return parser.parse_args()


def setup_logging():
    """Log to the console and append to logs/pipeline.log, in UTF-8 so Turkish and Arabic names survive."""
    config.LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    sys.stdout.reconfigure(errors="replace")      # a console that cannot show a letter prints "?"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.FileHandler(config.LOG_FILE, encoding="utf-8"), logging.StreamHandler(sys.stdout)],
    )


# ------------------------------------------------------------------- the steps
def extract(years, skip_extract):
    if skip_extract:
        log.info("Step 1 extract: skipped, using the files already in data/raw/")
        return
    log.info("Step 1 extract")
    usgs.extract(years)
    geonames.extract()


def stage(years):
    """Build the three staging tables, profile them and flag their invalid rows."""
    log.info("Step 2 profile and stage, then flag the invalid rows")
    quakes = staging.stage_earthquakes(years)
    staging.profile_earthquakes(quakes)
    quakes["invalid_reason"] = checks.flag_invalid_rows(quakes, checks.EARTHQUAKE_TESTS, "stg_earthquakes")
    completeness = checks.check_completeness(staging.read_usgs_counts(years), quakes)
    checks.check_mag_types(quakes)
    towns = staging.stage_towns()
    towns["invalid_reason"] = checks.flag_invalid_rows(towns, checks.TOWN_TESTS, "stg_towns")
    places = staging.stage_lebanese_places()
    places["invalid_reason"] = checks.flag_invalid_rows(places, checks.LEBANESE_PLACE_TESTS, "stg_lebanese_places")
    staging.save_staging({"stg_earthquakes": quakes, "stg_towns": towns, "stg_lebanese_places": places})
    return quakes, towns, places, completeness


def join_and_derive(quakes, towns, places):
    """Join the valid earthquakes to their nearest town (R3) and Lebanese place (R4),
    checking the row count after each join, then apply rules R2, R5 and R6."""
    log.info("Step 3 join and derive (valid rows only)")
    quakes, towns, places = checks.valid_rows(quakes), checks.valid_rows(towns), checks.valid_rows(places)
    events = nearest.add_nearest(quakes, towns, "town_key", "distance_to_town_km")
    checks.check_one_row_per_earthquake(quakes, events, "nearest town (R3)", "town_key")
    events = nearest.add_nearest(events, places, "lb_place_key", "distance_to_lebanon_km")
    checks.check_one_row_per_earthquake(quakes, events, "nearest Lebanese place (R4)", "lb_place_key")
    events = rules.derive(events)
    rules.log_answer(events, towns, places)
    return events


def quality(quakes, towns, places, events, completeness, years, run_time):
    """Build the warehouse tables, the quarantine table among them, and run the stop tests
    on them: nothing is loaded unless they all pass."""
    log.info("Step 4 quality: quarantine table and stop tests before loading")
    quarantine = checks.build_quarantine({"stg_earthquakes": (quakes, "event_id"),
                                          "stg_towns": (towns, "geonameid"),
                                          "stg_lebanese_places": (places, "geonameid")}, run_time)
    tables = warehouse.build_tables(events, checks.valid_rows(towns), checks.valid_rows(places),
                                    quarantine, completeness, years)
    checks.check_relationships(tables)
    for name, staged, loaded in [("stg_earthquakes -> fact_earthquake", quakes, "fact_earthquake"),
                                 ("stg_towns -> dim_town", towns, "dim_town"),
                                 ("stg_lebanese_places -> dim_lebanese_place", places, "dim_lebanese_place")]:
        checks.check_row_balance(name, entered=len(staged), loaded=len(tables[loaded]),
                                 quarantined=staged["invalid_reason"].notna().sum())
    return tables


def load(tables):
    log.info("Step 5 load the star schema into data/warehouse.db (one transaction)")
    warehouse.load(tables)


def run_steps(years, skip_extract, run_time):
    """The pipeline itself, step by step."""
    extract(years, skip_extract)
    quakes, towns, places, completeness = stage(years)
    events = join_and_derive(quakes, towns, places)
    tables = quality(quakes, towns, places, events, completeness, years, run_time)
    load(tables)


def main():
    args = parse_args()
    setup_logging()
    started = time.time()
    run_time = datetime.now(timezone.utc).isoformat(timespec="seconds")
    log.info("===== Pipeline run: years %d-%d%s =====", args.years[0], args.years[-1],
             ", extraction skipped" if args.skip_extract else "")
    if not config.CONTACT_EMAIL:
        log.warning("CONTACT_EMAIL is not set in .env: the User-Agent carries no contact address")
    try:
        run_steps(args.years, args.skip_extract, run_time)
    except Exception:
        log.exception("Pipeline FAILED")          # the traceback goes to the log too
        return 1
    log.info("===== Pipeline finished in %.0f s =====", time.time() - started)
    return 0


if __name__ == "__main__":
    sys.exit(main())
