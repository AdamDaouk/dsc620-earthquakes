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

from src import config
from src.extract import geonames, usgs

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


def main():
    args = parse_args()
    setup_logging()
    started = time.time()
    log.info("===== Pipeline run: years %d-%d%s =====", args.years[0], args.years[-1],
             ", extraction skipped" if args.skip_extract else "")
    if not config.CONTACT_EMAIL:
        log.warning("CONTACT_EMAIL is not set in .env: the User-Agent carries no contact address")
    try:
        if args.skip_extract:
            log.info("Step 1 extract: skipped, using the files already in data/raw/")
        else:
            log.info("Step 1 extract")
            usgs.extract(args.years)
            geonames.extract()
    except Exception:
        log.exception("Pipeline FAILED")          # the traceback goes to the log too
        return 1
    log.info("===== Pipeline finished in %.0f s =====", time.time() - started)
    return 0


if __name__ == "__main__":
    sys.exit(main())
