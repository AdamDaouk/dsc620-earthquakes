# Earthquakes Around Lebanon, Cyprus and Turkey

DSC 620 Data Engineering, LAU, Fall 2026, Topic 3. Adam Daouk, working alone.

An end-to-end data pipeline: it extracts two public sources, keeps the raw data untouched,
stages, joins and tests it, loads a star schema into SQLite, and answers the question in a
Dash dashboard. One command runs it, and running it twice gives exactly the same tables.

**Question.** From 2000 to 2025, how often did earthquakes of magnitude 4 or more strike the
region around Lebanon, Cyprus and Turkey (32 to 43 N, 25 to 45 E), where were they
concentrated, and which towns were closest to them, especially in Lebanon?

**Users.** Lebanese civil-protection planners, municipalities and insurers deciding where to
prepare, and residents who felt the February 2023 earthquake.

## The answer (data extracted on 21 November 2026)

**Region.** 5,194 earthquakes of magnitude 4 or more; 4,684 without the 510 aftershocks (rule R6).

- **How often:** about 200 a year, between 94 (2002, 2010) and 725 (2023). The peaks are
  2023 (339 aftershocks of the Pazarcık 7.8 and Elbistan 7.5 earthquakes of 6 February),
  2025 (a swarm of 351 events between Santorini and Amorgos in February, with no large
  mainshock, so it stays in the count without aftershocks), 2020 and 2011.
- **Where:** along the Hellenic arc (south of Crete, Karpathos, Santorini), the North and East
  Anatolian faults, and the Iran–Turkey and Iran–Iraq border regions.
- **Nearest towns:** towns on and near the south-east of Crete lead: Néa Anatolí is the
  nearest town of 202 earthquakes, Karpathos 193, Kaló Chorió 187 and Pýrgos 173; then Firá
  (Santorini) 110 and Anáfi 108, near the 2025 swarm. In Turkey: Timar, near Lake Van, 91 and
  Göksun 90.

**Lebanon.** 34 earthquakes within 100 km of a Lebanese place (rule R5), none of them an
aftershock. Seven were in 2008, in south Lebanon (Nabatieh and South governorates), within
2 km of a village; seven in 2023. The strongest was a magnitude 5.2 (mww) on 12 August 2024,
76 km from Qarha; the closest were 0.4 km from Borj Qalaouiyé (2008) and Taïr Falsay (2009).

![The dashboard](docs/dashboard.png)

## Sources

| Source | Type | Access | Volume | Updates | Terms |
|---|---|---|---|---|---|
| [USGS earthquake catalogue](https://earthquake.usgs.gov/fdsnws/event/1/) | API | `count` and `query` endpoints, GeoJSON, paged with `limit` and `offset`; no key | 5,194 events in 28 pages | continuous; events are revised after publication | U.S. public domain |
| [GeoNames](https://download.geonames.org/export/dump/) `cities1000.zip` and `LB.zip` | file | zipped tab-separated UTF-8 text, no header; no key | 172,046 towns; 24,746 Lebanese places | re-exported daily | CC BY 4.0, geonames.org |

## Architecture

![Architecture](docs/architecture.svg)

1. **Extract** (`src/extract/`): for each year, the USGS `count`, then the pages of 500 events;
   then the two GeoNames files. Every response is saved untouched in `data/raw/`, listed in
   `data/raw/manifest.csv` (source, file, URL, time, records, bytes, SHA-256). Requests carry a
   User-Agent with a contact e-mail, wait 1 s after each other, and retry network errors, 429
   and 5xx after 10, 20, 40 and 80 s (or as long as `Retry-After` asks). A GeoNames file is
   downloaded again only if it changed since our copy (`If-Modified-Since`, answer 304). A new
   download replaces a source's folder only once it is complete, so a re-run replaces files and
   a failed run leaves the previous ones intact.
2. **Profile and stage** (`src/transform/staging.py`): one typed staging table per source file
   in `data/staging.db`; the profiling numbers go to the log; invalid rows are flagged by the
   quarantine tests, never deleted.
3. **Join and derive** (`src/transform/nearest.py`, `rules.py`): nearest town and nearest
   Lebanese place by great-circle distance, with a row count check after each join; then the
   business rules.
4. **Quality** (`src/quality/checks.py`): 14 data tests with a severity, the quarantine and
   completeness tables, and the stop tests that must pass before anything is loaded.
5. **Load** (`src/load/warehouse.py`): the star schema in `data/warehouse.db`, rebuilt inside one
   transaction, with a checksum comparison against the previous run.

The dashboard (`dashboard/app.py`) reads only the warehouse.

## Run it from a fresh clone

You need Python 3.12 or 3.13, Git, and an internet connection (for the extraction, and for the
map outlines in the dashboard). A full run takes about 3 minutes, more when the GeoNames
download server is slow.

Windows (PowerShell or cmd):

```
git clone https://github.com/AdamDaouk/dsc620-earthquakes.git
cd dsc620-earthquakes
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python run_pipeline.py
.venv\Scripts\python dashboard\app.py
```

macOS or Linux:

```
git clone https://github.com/AdamDaouk/dsc620-earthquakes.git
cd dsc620-earthquakes
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python run_pipeline.py
.venv/bin/python dashboard/app.py
```

Then open http://127.0.0.1:8050 in a browser (stop the dashboard with Ctrl+C).
Edit `.env` to put your e-mail address in `CONTACT_EMAIL`: it is sent in the User-Agent header
as a courtesy to the sources. No key or password is needed; without it, the run still works and
the log warns.

| Command | What it does |
|---|---|
| `run_pipeline.py` | the whole pipeline, 2000 to 2025, log in `logs/pipeline.log` |
| `run_pipeline.py --skip-extract` | rebuild from the files already in `data/raw/`, without the network (a few seconds) |
| `run_pipeline.py --years 2023` or `--years 2019-2023` | a smaller run, as in the continuous integration |
| `python -m pytest` | the 23 unit tests (no network needed) |
| `scripts/show_table.py data/warehouse.db [table] [rows]` | a read-only look at the tables, their row counts and first rows |

## What a run produces

| Path | Layer | Content |
|---|---|---|
| `data/raw/usgs/`, `data/raw/geonames/` | raw | `count_<year>.json`, `earthquakes_<year>_page<nn>.geojson`, `cities1000.zip`, `LB.zip`, exactly as received |
| `data/raw/manifest.csv` | raw | one row per raw file: source, file, URL, extraction time (UTC), number of records (for a count file: the number USGS reports), bytes, SHA-256 |
| `data/staging.db` | staging | `stg_earthquakes`, `stg_towns`, `stg_lebanese_places`, each with an `invalid_reason` column |
| `data/warehouse.db` | warehouse | the star schema below, plus `quarantine` and `completeness` |
| `logs/pipeline.log` | | every run: profiling numbers, test results, row counts, checksums |

## Data model

![Star schema](docs/schema.svg)

**Grain of `fact_earthquake`: one row per earthquake (one USGS event).** It is the finest level
the question needs: every count in the answer (per year, per band, per town, near Lebanon, with
or without aftershocks) is a count of fact rows filtered through the dimensions. The date key is
the UTC date as `YYYYMMDD`; the town and Lebanese place keys are GeoNames ids.

## Business rules and data tests

- [docs/business_rules.md](docs/business_rules.md): R1 region, R2 magnitude bands, R3 nearest
  town, R4 nearest Lebanese place, R5 within 100 km of Lebanon, R6 aftershocks. Their numbers
  live in `src/config.py`.
- [docs/data_tests.md](docs/data_tests.md): the 14 tests run on every pipeline run
  (9 quarantine, 3 stop, 2 warn) and their results. On the current data, no row is
  quarantined, every year is complete (5,194 events received for 5,194 reported), and the row
  counts add up: entered = loaded + quarantined for every table.

## Reliability

- **Idempotent:** the load rebuilds every table inside one transaction. Each run compares the
  checksum of every table with the previous run and logs `Re-run check: every table is
  identical to the previous run` when nothing changed.
- **Safe to fail:** a failed download keeps the previous raw files; a failed stop test loads
  nothing; a failed load rolls back and keeps the previous warehouse.
- **Continuous integration** (`.github/workflows/ci.yml`): on every push, GitHub Actions runs
  the unit tests, a one-year end-to-end run, a second run that must change nothing, and the
  dashboard's callbacks, on Python 3.12 and 3.13.

## Limitations

- Magnitude types differ (mb 4,014 events, mwr 349, ml 283, mww 273, ...): a 4.2 mb is not the
  same measurement as a 4.2 mww. The type is kept in the warehouse and shown in the dashboard.
- The USGS catalogue is a global catalogue: below magnitude 4.5 it is less complete in some
  years and areas than the national catalogues.
- 2,284 events (44%) sit at exactly 10 km depth, the depth USGS fixes when it is unknown.
- Rule R6 uses a fixed 100 km circle: in the 30 days after Pazarcık, 123 events between 100 and
  300 km from its epicentre are not flagged, although its rupture ran far along the fault.
- The box reaches Greece, Crete and Iran; the Lebanon answers use their own rules (R4, R5).

## Repository

```
run_pipeline.py            one command: extract, stage, join, test, load
src/config.py              every setting and rule number (contact e-mail from .env)
src/extract/               usgs.py, geonames.py, common.py (polite GET, raw layer, manifest)
src/transform/             staging.py, nearest.py (haversine), rules.py (R2, R5, R6)
src/quality/checks.py      the data tests, quarantine, completeness
src/load/warehouse.py      star schema, one-transaction load, re-run check
dashboard/app.py           the Dash application (styles in dashboard/assets/)
tests/                     pytest unit tests
docs/                      business rules, data tests, diagrams, demo sheet, AI log, proposal
docs/report/               the report: report.tex (LaTeX), its figures, and report.pdf
docs/slides/               the talk: slides.pdf and speaker_notes.md
scripts/proof_topic3.py    the proof-of-access script of the proposal, kept unchanged as history
scripts/show_table.py      a read-only look at the tables of staging.db or warehouse.db
.github/workflows/ci.yml   continuous integration
```

`scripts/proof_topic3.py` is kept as it was submitted with the proposal; do not run it inside
the project folder, as it would replace `data/raw/`.

## AI assistant

I used Claude (Anthropic) as a coding assistant; [docs/ai_log.md](docs/ai_log.md) lists what it
helped with in each session. I made no changes of my own to its output, but I verified all of it,
and I take full responsibility for the code and the report.

Data: USGS earthquake catalogue (public domain); GeoNames (CC BY 4.0, https://www.geonames.org).
