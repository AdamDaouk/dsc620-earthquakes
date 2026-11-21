# Live demo sheet

The talk lasts 10 minutes plus 5 minutes of questions. The course suggests: question and
sources (2 min), architecture (2), live run of the pipeline (2), dashboard and answer (2), one
problem found in the data and how it was solved (2).

## Opening PowerShell in the project folder

Open File Explorer, go to the project folder, click in the address bar, type `powershell`
and press Enter. Every command below is typed in that window. Make the text large with
Ctrl + mouse wheel.

## The evening before

1. `.venv\Scripts\python run_pipeline.py` - the full run, about 3 minutes. The last lines must
   read `Re-run check: ...` and `===== Pipeline finished in ... s =====`.
2. `.venv\Scripts\python -m pytest` - must end with `23 passed`.
3. `.venv\Scripts\python dashboard\app.py`, open http://127.0.0.1:8050, check that the page and
   the map show, then press Ctrl+C in the window to stop it.

## Within the hour before the talk

Run `.venv\Scripts\python run_pipeline.py` once more. GeoNames re-exports its files every day
and USGS revises events, so this run makes the one during the talk compare itself with a
download from the same day: it should end with `Re-run check: every table is identical to the
previous run`.

## Just before the talk

1. Open two PowerShell windows in the project folder.
2. Window 2: `.venv\Scripts\python dashboard\app.py`, then open http://127.0.0.1:8050 in the browser.
3. Window 1, plan A (internet in the room): start `.venv\Scripts\python run_pipeline.py` when
   the talk begins; it will have finished when the live-run part comes, about 4 minutes later.

## Live run (2 minutes), window 1

Plan A: scroll through the full run that started with the talk. Plan B (no internet, or no
time): type `.venv\Scripts\python run_pipeline.py --skip-extract`, which rebuilds everything
from `data\raw\` in a few seconds. If plan A fails because the network is down, the log ends
with `Pipeline FAILED` after the retries, and `data\raw\` still holds the previous download:
run plan B. That shows two reliability features in one go.

If a table says `CHANGED (was ... rows, checksum ...)`, a source really changed since the run
before (a new GeoNames export, or an event revised by USGS). Say so: the check is doing its job.
Then run plan B once; a second run on the same raw files says the tables are identical.

Point at, in order:

1. Step 1: `USGS 2023: 725 events received in 2 page(s); USGS count: 725` (pagination, and the
   count check), then the GeoNames downloads.
2. Step 2: the profiling lines (`730 place strings lost letters to '?'`, the magnitude types),
   the quarantine tests (`0 row(s) fail`), `26 of 26 years complete`, and the warning on the 3
   events of type `m`.
3. Step 3: `5194 rows before, 5194 after` for both joins (the stop test).
4. Step 4: the relationships, and `5194 entered = 5194 loaded + 0 quarantined`.
5. Step 5: `unchanged since the previous run` on every table, and `Re-run check: every table
   is identical to the previous run`: the proof that a re-run changes nothing.

## Dashboard and answer (2 minutes)

1. Region tiles: 5,194 earthquakes, 510 aftershocks, strongest 7.8 (mww, 6 February 2023).
2. Map: the Hellenic arc, the North and East Anatolian faults, the Iran-Turkey border. Hover the large dark
   dot of 2023: magnitude type, depth, nearest town.
3. Per year: the orange parts are the aftershocks of 2011 (Van), 2020 (Samos), 2023. Switch
   Aftershocks to Exclude: 2023 falls from 725 to 386, but 2025 stays at 563, because the
   Santorini-Amorgos swarm of February 2025 had no mainshock of 7.0 or more.
4. Towns: south-east Crete and the islands around it are the nearest towns of the most earthquakes.
5. Lebanon: 34 earthquakes within 100 km; the 2008 cluster in south Lebanon; the table with the
   nearest Lebanese place; the strongest, 5.2 in August 2024. Move the year slider to show
   that every number follows the filters.

## One problem found in the data (2 minutes), pick one

- **Lost letters:** 730 USGS place names lose letters outside Latin-1 (`Nurda??` for Nurdağı),
  so town names come from GeoNames, where they are intact.
- **Missing Lebanese towns:** only 50 Lebanese towns are in cities1000 inside the box, because
  it keeps places with more than 1,000 people on record (plus administrative seats: 11 of the 50)
  and only 42 of the 3,723 Lebanese populated places have a population figure. So the Lebanon
  answers use LB.zip (rule R4).
- **A swarm is not an aftershock sequence:** 351 events in February 2025 near Santorini, none of
  7.0 or more, so rule R6 does not remove them.

## Likely questions, and where the answer is in the code

| Question | Answer, and where |
|---|---|
| How do you paginate? | `extract_year` in `src/extract/usgs.py`: `limit` 500, `offset` from 1, stop at a page that is not full |
| Rate limits and errors? | `polite_get` and `wait_before_retry` in `src/extract/common.py`: retries on network errors, 429 and 5xx after 10, 20, 40, 80 s or as long as `Retry-After` asks, 1 s pause after every request, no retry on a 4xx |
| Why not download GeoNames every time? | `extract` in `src/extract/geonames.py` sends `If-Modified-Since`; GeoNames answers 304 when the daily export has not changed, and the copy in `data/raw/` is kept |
| Is the raw data untouched? | `save_raw` writes the response bytes as received; the SHA-256 in `manifest.csv` proves it |
| What if you run it twice? | raw folders are replaced (`publish_folder`), the warehouse is rebuilt in one transaction (`load` in `src/load/warehouse.py`), and the checksums are compared |
| What is the grain? | one row per earthquake (one USGS event) in `fact_earthquake` |
| How do you compute the distance? | `haversine_km` in `src/transform/nearest.py`, Earth radius 6,371 km |
| How do you know the join did not duplicate rows? | `check_one_row_per_earthquake` in `src/quality/checks.py` stops the pipeline otherwise |
| Why is the quarantine empty? | the data passed every test; the unit tests in `tests/test_checks.py` show that the tests catch bad rows |
| How does the aftershock rule work? | `find_sequences` in `src/transform/rules.py`: mainshocks taken largest first, then earliest; an event keeps the first mainshock that claims it |
| Why SQLite? | one file, no server, transactions and foreign keys, enough for 5,000 rows |
| What would you do next? | incremental extraction with `updatedafter` (USGS revises events), an aftershock window along the rupture instead of a circle, national catalogues for small magnitudes |
