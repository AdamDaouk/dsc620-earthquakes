# DSC 620 project: Earthquakes Around Lebanon, Cyprus and Turkey

Course project for DSC 620 Data Engineering at LAU (35% of the course grade).
Student: Adam Daouk, working alone, Topic 3. Instructor: Ahmad Audi.
The proposal is validated. The instructor's feedback is in `course/instructor_feedback.txt`
and is built into the design below. Several teams work on earthquakes this term: this
question, code and report must be my own.

Deadline: **Tuesday 8 December 2026, 09:00 Beirut time**. Submit the GitHub repository tagged
`v1.0` (later commits are not graded), the report (PDF, 6 to 8 pages) and the slides (PDF).
Presentation between 8 and 11 December: 10 minutes plus 5 minutes of questions, with a live
run of the pipeline and the dashboard.

Read also: `course/DSC620-Project.pdf` (the instructions; use the "Alone" column of the Scope
table and the Grading table as the checklist) and `docs/Data_Engineering_Project_Proposal.pdf` (my proposal).

## How to work with me (read this first)

I must be able to explain every line of this code in the Q&A (10 points, individual, and "the
assistant wrote it" is not an answer). So:

- Work one phase at a time and stop at the end of each phase so I can run it and ask questions.
  Before writing code, say in a few lines what you will do and why.
- Keep the code plain: small functions, clear names, short comments that explain why.
  Use only the Python 3.13 standard library, requests, pandas, numpy, plotly, dash, pytest and
  python-dotenv. No other frameworks, no ORMs, no classes where a function will do.
- After each phase, explain what changed in plain language and how to run it.
- Do not commit or push unless I ask. When a phase works, suggest a short commit message.
- At the end of each session, add a line to `docs/ai_log.md`: the date and what you helped with,
  with an empty "What I changed:" for me to fill in. The report must disclose this.
- Never put secrets in code or commits. `.env`, `data/`, `logs/` and `course/` are never committed.

## The question

From 2000 to 2025, how often did earthquakes of magnitude 4 or more strike the region around
Lebanon, Cyprus and Turkey (32 to 43 N, 25 to 45 E), where were they concentrated, and which
towns were closest to them, especially in Lebanon?

Two kinds of answers, always kept separate (in the code, the warehouse, the dashboard and the report):
- **Region:** earthquakes per year, with and without aftershocks; a map of epicentres; the towns
  nearest to the most earthquakes.
- **Lebanon:** earthquakes within 100 km of Lebanon per year; the Lebanese places nearest to them.

Users: Lebanese civil-protection planners, municipalities and insurers, and residents who felt
the February 2023 earthquake.

## Sources (two sources, two types, no keys)

| Source | Type | Access |
|---|---|---|
| USGS earthquake catalogue | API | `https://earthquake.usgs.gov/fdsnws/event/1/query` with `format=geojson`, paged with `limit` and `offset` (offset starts at 1, at most 20,000 events per request), `orderby=time-asc`. The same parameters on `.../fdsnws/event/1/count` return the number of matching events. Public domain. Events are revised after publication. |
| GeoNames | file | `https://download.geonames.org/export/dump/cities1000.zip` (towns of 1,000+ people, all countries) and `https://download.geonames.org/export/dump/LB.zip` (every Lebanese place). Tab-separated UTF-8, no header, 19 columns (names in the GeoNames readme). CC BY 4.0. |

`scripts/proof_topic3.py` is the working proof script from the proposal: reuse its code
(retries with Retry-After, polite pause, User-Agent with a contact e-mail, untouched raw files,
manifest). Proof run on 14 Nov 2026: 725 events of magnitude 4+ in the box for 2023 (two pages
of 500); 171,907 towns in cities1000, 4,738 of them inside the box.

## Instructor feedback and how we address it

1. **Aftershocks dominate some years** (February 2023 adds hundreds). Business rule R6 flags them;
   the dashboard and the report show counts with and without aftershocks.
2. **The box reaches Greece, Crete and Iran.** Fine, but the Lebanon answers stay separate, and
   "within 100 km" is written as rule R5.
3. **Magnitude types differ** (a 4.2 mb is not a 4.2 mww). Keep `mag_type` as a column, show it
   in the dashboard, and say so in the report's limitations.
4. **Completeness.** For every year, compare the events received with the count from the USGS
   `count` endpoint (same parameters). Store the comparison in a `completeness` table and test it.
5. **Nearest town.** Great-circle (haversine) distance, and the row count must be the same before
   and after each nearest-place join: one row per earthquake.
6. **Lebanese towns.** cities1000 keeps only places with 1,000+ inhabitants on record, and very
   few Lebanese places have a population figure in GeoNames (the instructor counted 42 of 3,723
   populated places in LB.zip). Count the Lebanese towns in cities1000 inside the box and log the
   number for the report. For everything about Lebanon, use LB.zip, feature class P.

## Business rules (write them in `docs/business_rules.md`, with the numbers in `src/config.py`)

- **R1 Region:** epicentres inside 32 to 43 N and 25 to 45 E.
- **R2 Magnitude band:** 4.0 to 4.9, 5.0 to 5.9, 6.0 to 6.9, 7.0 and above.
- **R3 Nearest town:** the cities1000 town (inside the box plus a 1 degree margin) at the smallest
  great-circle distance from the epicentre (Earth radius 6,371 km).
- **R4 Nearest Lebanese place:** the LB.zip place of feature class P at the smallest great-circle
  distance, excluding abandoned, historical and destroyed places (feature codes PPLQ, PPLH, PPLW).
- **R5 Within 100 km of Lebanon:** the distance from R4 is 100 km or less.
- **R6 Aftershock:** an event below magnitude 7.0 that occurs at most 30 days after, and at most
  100 km from, an event of magnitude 7.0 or more. Its `sequence_id` is that mainshock's event id
  (if several qualify, the largest, then the earliest). Events of 7.0 or more are never flagged.

## Known data traps

- USGS `place` strings lose letters outside Latin-1 (Nurdağı appears as `Nurda??`). Town names
  come from GeoNames, where they are intact.
- Read GeoNames with `dtype=str`, `keep_default_na=False` (Namibia's code is "NA") and
  `quoting=csv.QUOTE_NONE` (some names contain quote characters).
- USGS `time` and `updated` are milliseconds since the epoch, in UTC. Dates are UTC dates.
- The box also covers parts of Greece, Syria, Iraq, Iran, Armenia and Georgia, so the nearest
  town (R3) can be in any of these countries. That is fine: its country is an attribute.

## Requirements (working alone)

- **Extraction (15 pts):** full extraction by code; every response saved untouched in `data/raw/`
  with `data/raw/manifest.csv` (source, URL, time, number of records); re-running replaces
  files, never duplicates them; pagination, errors, rate limits and politeness handled.
- **Transformation (12):** one staging table per source file; joins with row counts checked
  before and after; documented business rules.
- **Data quality (8):** at least 5 tests on every run; failing rows go to a `quarantine` table
  with the reason, never silently deleted; the log reports rows entered, loaded and quarantined,
  and the numbers add up.
- **Warehouse (10):** star schema in SQLite with a stated grain; idempotent loading (a second run
  produces exactly the same tables).
- **Dashboard (5):** Dash app reading only from the warehouse; at least 2 charts and 1 interactive filter.
- **Engineering (5):** `python run_pipeline.py` runs everything and writes a log; at least 3
  pytest unit tests; README that works from a fresh clone; `requirements.txt` with versions;
  `.env.example`; `.gitignore` excluding `.env`, `data/`, `logs/` and `course/`.
- **Bonus (up to +5):** continuous integration with GitHub Actions (unit tests and a small
  end-to-end run, for example one year, on every push).
- **Deductions to avoid:** a committed key or password (-10); a pipeline that does not run by
  following the README (-10).

## Design

```
README.md, requirements.txt, .env.example, .gitignore, run_pipeline.py
src/config.py          years, region box, rule thresholds, contact e-mail (from .env)
src/extract/           usgs.py, geonames.py
src/transform/         staging.py, nearest.py (haversine, nearest place), rules.py (R2, R5, R6)
src/quality/           checks.py (data tests, quarantine, completeness)
src/load/              warehouse.py (schema and loading)
dashboard/app.py       the Dash application
tests/                 pytest unit tests
scripts/               proof_topic3.py (kept as history)
docs/                  architecture and schema diagrams, business_rules.md, ai_log.md, report, slides
course/                course PDF and instructor feedback (not committed)
data/, logs/           created by the pipeline (not committed)
```

1. **Extract.** USGS one year at a time from 2000 to 2025: first the `count` request, then the
   pages. Raw files `data/raw/usgs/count_<year>.json` and `earthquakes_<year>_page<nn>.geojson`;
   GeoNames `data/raw/geonames/cities1000.zip` and `LB.zip`.
2. **Profile and stage.** Log the profiling numbers below. `stg_earthquakes`: rename, cast, UTC
   times, drop duplicate event ids keeping the latest `updated`, flag invalid rows. `stg_towns`
   (cities1000 inside the box plus the margin) and `stg_lebanese_places` (LB.zip, class P, R4
   exclusions).
3. **Join and derive.** Nearest town (R3) and nearest Lebanese place (R4) with numpy, each with a
   row-count check; then R2, R5 and R6.
4. **Quality.** Tests with a severity:
   - quarantine: unique event id; not null (time, magnitude, latitude, longitude); accepted values
     (event type is earthquake); ranges (magnitude 4 to 10, depth -10 to 700 km, coordinates inside
     the box); Lebanese places inside Lebanon (about 32.9 to 34.8 N, 35.0 to 36.8 E).
   - stop: one row per earthquake after each join; every fact row's keys exist in their dimensions;
     rows entered = loaded + quarantined.
   - warn: events received per year equal the USGS count; `mag_type` in the known list.
5. **Load.** SQLite file `data/warehouse.db`, rebuilt inside one transaction so a re-run gives
   identical tables (prove it with row counts and a checksum).
   - `fact_earthquake`, grain one earthquake event: event_id, date_key, town_key, lb_place_key,
     band_key, magnitude, mag_type, depth_km, latitude, longitude, distance_to_town_km,
     distance_to_lebanon_km, near_lebanon, is_aftershock, sequence_id.
   - `dim_date` (date_key as YYYYMMDD, date, year, month, quarter); `dim_town` (town_key =
     geonameid, name, country_code, population, latitude, longitude); `dim_lebanese_place`
     (lb_place_key = geonameid, name, feature_code, admin1_code, latitude, longitude);
     `dim_magnitude_band`.
   - Also `quarantine` (source, record id, reason, run time) and `completeness` (year, USGS count,
     received, match).
6. **Serve.** `dashboard/app.py` with two clearly separate sections:
   - Region: map of epicentres coloured by magnitude band (magnitude type in the hover), bar chart
     of earthquakes per year, top nearest towns.
   - Lebanon (within 100 km): earthquakes per year near Lebanon, and the events with their nearest
     Lebanese place and distance.
   - Filters: year range, magnitude band, include or exclude aftershocks.
7. **Run.** `run_pipeline.py` runs steps 1 to 5 in order and logs to `logs/pipeline.log` and the
   console. `--skip-extract` rebuilds from `data/raw/` without the network (a safety net for the
   live demo). `--years` limits the run (used by CI).

Profiling numbers to log for the report: events received versus the USGS count per year;
Lebanese towns in cities1000 inside the box; LB.zip class P places, how many remain after the R4
exclusions, and how many have a population figure; aftershocks per year (2023 in particular);
quarantined rows by reason; events per magnitude type.

## Report and presentation (last)

Report sections: question and users; sources table and what profiling revealed (including the
numbers above); architecture diagram (raw, staging, warehouse layers); extraction; transformation
and data quality with real row counts; data model (star schema diagram, grain, why); results with
dashboard screenshots, region and Lebanon kept separate, counts with and without aftershocks;
running and reliability (log, proof that a re-run changes nothing); limitations (magnitude types,
USGS catalogue coverage, the box) and next steps; AI assistant disclosure. Written in LaTeX with
my own template.

Talk (10 minutes): question and sources (2), architecture (2), live run (2), dashboard and
answer (2), one problem found in the data and how it was solved (2), for example the `Nurda??`
place names or the missing Lebanese towns in cities1000.
