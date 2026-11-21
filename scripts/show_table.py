"""Look inside one of the pipeline's SQLite databases (read-only).

    python scripts/show_table.py data/warehouse.db                    the tables and their row counts
    python scripts/show_table.py data/warehouse.db fact_earthquake    the first 5 rows of a table
    python scripts/show_table.py data/staging.db stg_towns 20         the first 20 rows
"""

import sqlite3
import sys
from pathlib import Path

import pandas as pd


def main(arguments):
    database = Path(arguments[0]).resolve()
    connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)    # read-only: it can't change anything
    try:
        if len(arguments) == 1:
            tables = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
            for (table,) in tables.fetchall():
                rows = connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                print(f"{table:<22} {rows:>9,} rows")
            return
        table = arguments[1]
        limit = int(arguments[2]) if len(arguments) > 2 else 5
        rows = pd.read_sql_query(f'SELECT * FROM "{table}" LIMIT {limit}', connection)
        pd.set_option("display.width", 250)
        pd.set_option("display.max_columns", 30)
        print(rows.to_string())
    finally:
        connection.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")      # a console that cannot show a letter prints "?"
    main(sys.argv[1:])
