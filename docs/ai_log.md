# AI assistant log

The course allows AI assistants when their use is disclosed. One line per working session:
the date, what the assistant helped with, and what I changed in its output. The report's
"AI assistant disclosure" section is written from this log.

- **2026-11-21** (Claude Code, model Claude Opus 5.5): Phase 1, repository layout, configuration (`src/config.py`), extraction of USGS and GeoNames with the raw layer and manifest (`src/extract/`), `run_pipeline.py` with logging, first unit tests, `docs/business_rules.md`. Phase 2, staging and profiling (`src/transform/staging.py`), quarantine and warn tests (`src/quality/checks.py`), their unit tests. Phase 3, nearest town and nearest Lebanese place with the haversine distance (`src/transform/nearest.py`), rules R2, R5, R6 (`src/transform/rules.py`), the one-row-per-earthquake stop test, unit tests. Phase 4, the SQLite star schema loaded in one transaction with a re-run checksum check (`src/load/warehouse.py`), the quarantine and completeness tables, the relationships and row-balance stop tests, `docs/data_tests.md`, unit tests. Phase 5, the Dash dashboard (`dashboard/app.py`, region and Lebanon sections, three filters, colours checked with a colour-vision validator) and its screenshot. Installed Git and committed each phase. What I changed:
