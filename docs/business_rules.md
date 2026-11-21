# Business rules

The rules that turn the raw data into the answer to the question. Every number is a
constant in `src/config.py` (its name is given in brackets), so a rule changes in one place.

Two kinds of answers are always kept separate: **Region** (rules R1 to R3 and R6) and
**Lebanon** (rules R4 and R5).

## R1 Region

An earthquake belongs to the study when its epicentre lies inside **32 to 43 N and 25 to 45 E**,
borders included (`REGION`), and its magnitude is **4.0 or more** (`MIN_MAGNITUDE`), from
**2000 to 2025** (`FIRST_YEAR`, `LAST_YEAR`), UTC dates.

- Applied in the USGS search itself (extraction), and checked again by a data test: an
  epicentre outside the box is quarantined. Code: `search_params` in `src/extract/usgs.py`,
  `outside_region` in `src/quality/checks.py`.
- The box is centred on Lebanon, Cyprus and Turkey but also covers parts of Greece, Syria,
  Iraq, Iran, Armenia and Georgia. That is fine: the country of the nearest town is an
  attribute, and the Lebanon answers come from R4 and R5, not from the box.

## R2 Magnitude band

| band_key | band | magnitudes |
|---|---|---|
| 1 | 4.0 to 4.9 | 4.0 <= m < 5.0 |
| 2 | 5.0 to 5.9 | 5.0 <= m < 6.0 |
| 3 | 6.0 to 6.9 | 6.0 <= m < 7.0 |
| 4 | 7.0 and above | m >= 7.0 |

(`MAGNITUDE_BANDS`) Each band includes its lower bound and excludes its upper bound, so every
magnitude falls in exactly one band. Magnitudes are compared as published by USGS, whatever
their type (see the limitation below). Code: `magnitude_band` in `src/transform/rules.py`.

## R3 Nearest town

The nearest town of an earthquake is the **cities1000** town at the smallest great-circle
distance from the epicentre, computed with the haversine formula and an Earth radius of
**6,371 km** (`EARTH_RADIUS_KM`).

- Candidate towns: those inside the region box widened by **1 degree** on every side
  (`TOWN_MARGIN_DEGREES`), so that an earthquake near the edge of the box can still find a
  nearest town that lies just outside it.
- The join must keep **one row per earthquake**: the row count is checked before and after
  (a stop test).
- Code: candidates in `stage_towns` (`src/transform/staging.py`), distances and join in
  `haversine_km` and `add_nearest` (`src/transform/nearest.py`), row-count check in
  `check_one_row_per_earthquake` (`src/quality/checks.py`).

## R4 Nearest Lebanese place

The nearest Lebanese place is the **LB.zip** place of feature class **P** (populated place,
`LEBANESE_FEATURE_CLASS`) at the smallest great-circle distance from the epicentre, excluding
abandoned (**PPLQ**), historical (**PPLH**) and destroyed (**PPLW**) places
(`EXCLUDED_FEATURE_CODES`).

- Why LB.zip and not cities1000: cities1000 keeps only places with more than 1,000 inhabitants
  on record, plus the seats of administrative areas, and very few Lebanese places have a
  population figure in GeoNames (the instructor counted 42 of 3,723 populated places in LB.zip).
  So cities1000 has only 50 Lebanese towns inside the box: 39 with a population figure and 11
  district seats without one. The pipeline logs these counts.
- Same row-count check as R3: one row per earthquake.
- Code: candidates in `stage_lebanese_places` (`src/transform/staging.py`), join in `add_nearest`.

## R5 Within 100 km of Lebanon

An earthquake is **near Lebanon** when its R4 distance is **100 km or less** (`NEAR_LEBANON_KM`).
All the Lebanon answers (earthquakes per year near Lebanon, nearest Lebanese places) use only
these earthquakes. The distance is rounded to 0.1 km before the comparison, so the rule agrees
with the distance shown in the dashboard. Code: `near_lebanon` in `src/transform/rules.py`.

## R6 Aftershock

An earthquake is an **aftershock** when its magnitude is below **7.0** (`MAINSHOCK_MAGNITUDE`)
and it occurs **after**, and at most **30 days** after (`AFTERSHOCK_MAX_DAYS`), an earthquake of
magnitude 7.0 or more (a mainshock), at a great-circle distance of at most **100 km** from it
(`AFTERSHOCK_MAX_KM`).

- Its `sequence_id` is the event id of that mainshock. If several mainshocks qualify, the
  largest is chosen, then the earliest.
- Earthquakes of magnitude 7.0 or more are never flagged, and their own `sequence_id` is empty.
- Why: the February 2023 sequence alone adds hundreds of events (instructor's feedback), so
  the yearly counts are shown with and without aftershocks.
- This is a simple fixed window. It ignores the aftershocks of smaller mainshocks, and an
  unrelated earthquake inside the window would be counted as an aftershock. It also leaves
  swarms without a large mainshock untouched: the February 2025 swarm between Santorini and
  Amorgos (351 events of magnitude 4+, the largest 5.3) stays in the counts without aftershocks.
- Code: `find_sequences` in `src/transform/rules.py`. The mainshocks are taken largest first,
  then earliest, and an event keeps the first mainshock that claims it.

## Limitation shared by all rules: magnitude types

USGS publishes magnitudes of different types (mb, mwr, mww, ...). A 4.2 mb and a 4.2 mww are
not the same measurement, so the magnitude type is kept as a column (`mag_type`) in the
warehouse, shown in the dashboard, and discussed in the report's limitations.
