# Earthquakes Around Lebanon, Cyprus and Turkey

DSC 620 Data Engineering, LAU, Fall 2026. Topic 3. Adam Daouk, working alone.

**Question.** From 2000 to 2025, how often did earthquakes of magnitude 4 or more strike the
region around Lebanon, Cyprus and Turkey (32 to 43 N, 25 to 45 E), where were they
concentrated, and which towns were closest to them, especially in Lebanon?

> Work in progress: phases 1 to 5 of 6 (extraction, staging, joins and rules, quality and
> warehouse, dashboard) are done. This README is completed in phase 6.

## Sources

| Source | Type | Access | Terms |
|---|---|---|---|
| USGS earthquake catalogue | API | FDSN event service, GeoJSON, paged with `limit` and `offset`, no key | U.S. public domain |
| GeoNames `cities1000.zip` and `LB.zip` | file | zipped tab-separated UTF-8 text, no key | CC BY 4.0 (geonames.org) |

## Run it

Needs Python 3.12 or 3.13 and an internet connection (for the extraction).

Windows (PowerShell or cmd):

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python run_pipeline.py
```

macOS or Linux:

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python run_pipeline.py
```

Put your e-mail address in `.env` (it goes in the User-Agent header, as a courtesy to the sources).

Options: `--years 2023` or `--years 2019-2023` limits the run; `--skip-extract` rebuilds from
the files already in `data/raw/`, without the network.

Unit tests: `.venv\Scripts\python -m pytest` (Windows) or `.venv/bin/python -m pytest`.

## What a run produces (so far)

- `data/raw/usgs/`: `count_<year>.json` (the number of events USGS reports) and
  `earthquakes_<year>_page<nn>.geojson` (the events, 500 per page), exactly as received.
- `data/raw/geonames/`: `cities1000.zip` and `LB.zip`, exactly as received.
- `data/raw/manifest.csv`: one row per raw file: source, file, URL, extraction time (UTC),
  number of records (for a count file: the number USGS reports), size and SHA-256.
- `data/staging.db` (SQLite): one typed staging table per source file, `stg_earthquakes`,
  `stg_towns` and `stg_lebanese_places`. Each has an `invalid_reason` column, filled by the
  quarantine tests of `src/quality/checks.py` (empty when the row passes every test).
- `logs/pipeline.log`: the log of every run, with the profiling numbers and the test results.
