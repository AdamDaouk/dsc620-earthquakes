# Data tests

Every pipeline run executes these 14 tests (code: `src/quality/checks.py`). Each has a severity:

- **quarantine**: the rows that fail are set aside in the `quarantine` table with the reason,
  never silently deleted. They are flagged in the staging tables (`invalid_reason`) and are not
  loaded into the star schema.
- **stop**: the pipeline stops before loading anything, because the pipeline itself is wrong.
- **warn**: the problem is written to the log and the rows are kept.

| # | Test | Kind | Severity | Table | A row fails when |
|---|---|---|---|---|---|
| 1 | Unique event id | unique | quarantine | stg_earthquakes | its event id appears again with a later `updated` time (the latest version is kept) |
| 2 | Required fields | not null | quarantine | stg_earthquakes | event id, time, magnitude, latitude or longitude is missing |
| 3 | Event type | accepted values | quarantine | stg_earthquakes | the type is not `earthquake` (USGS also lists quarry blasts and explosions) |
| 4 | Magnitude | range | quarantine | stg_earthquakes | the magnitude is outside 4.0 to 10.0 |
| 5 | Depth | range | quarantine | stg_earthquakes | the depth is outside -10 to 700 km |
| 6 | Region box (R1) | range | quarantine | stg_earthquakes | the epicentre is outside 32 to 43 N, 25 to 45 E |
| 7 | Unique geonameid | unique | quarantine | stg_towns, stg_lebanese_places | the geonameid (the key of the dimension) appears twice |
| 8 | Required fields | not null | quarantine | stg_towns, stg_lebanese_places | geonameid, name, latitude or longitude is missing |
| 9 | Inside Lebanon | range | quarantine | stg_lebanese_places | the place is outside 32.9 to 34.8 N, 35.0 to 36.8 E |
| 10 | One row per earthquake | row count | stop | after each nearest-place join (R3, R4) | the row count changes, an event appears twice, or an earthquake gets no place |
| 11 | Relationships | relationships | stop | fact_earthquake | a date, town, Lebanese place or band key is missing from its dimension |
| 12 | Row balance | row count | stop | each staging table against its warehouse table | rows entered differ from rows loaded + rows quarantined |
| 13 | Completeness | row count | warn | per year | the events received differ from the number the USGS `count` endpoint reports |
| 14 | Magnitude type | accepted values | warn | stg_earthquakes | the magnitude type is missing or not one that USGS documents |

The database enforces the same rules a second time: primary keys (one row per event id,
per geonameid, per date), foreign keys from the fact table to every dimension
(`PRAGMA foreign_keys = ON`), and `CHECK` constraints on the 0/1 flags.

## Results on the data of 21 November 2026 (2000 to 2025)

| Table | Rows entered | Loaded | Quarantined |
|---|---|---|---|
| stg_earthquakes -> fact_earthquake | 5,194 | 5,194 | 0 |
| stg_towns -> dim_town | 6,043 | 6,043 | 0 |
| stg_lebanese_places -> dim_lebanese_place | 3,713 | 3,713 | 0 |

- No row failed a quarantine test. The USGS catalogue is reviewed and the API already applies
  the region box and the magnitude filter; the tests are there for the day it is not so. The
  unit tests (`tests/test_checks.py`) feed them bad rows to prove that they catch them.
- Completeness: 26 of 26 years complete, 5,194 events received for 5,194 reported.
- Magnitude type: 3 events have the type `m`, which does not say which scale was used (warn).
- The stop tests all passed: 5,194 rows before and after both joins, every fact key found in
  its dimension, and the row counts above add up.
