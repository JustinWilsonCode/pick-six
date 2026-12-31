"""Copy the saved picks, scores and explanations into Postgres.

Run:  python -m api.load    (with DATABASE_URL set)

The files stay the record. Each run rebuilds the tables from them in one transaction, so a
failed run leaves the database as it was.
"""

import os
import sys
from pathlib import Path

from psycopg.types.json import Jsonb

from api.database import connect
from api.store import Store

SCHEMA = Path(__file__).with_name("schema.sql")
PICKS = [
    "game_id",
    "season",
    "week",
    "kickoff",
    "away_team",
    "home_team",
    "pick",
    "home_win_probability",
    "away_qb_id",
    "home_qb_id",
    "qb_uncertain",
    "spread_line",
    "made_at",
    "factors",
    "stats",
]
RESULTS = ["game_id", "home_score", "away_score"]
EXPLANATIONS = ["game_id", "season", "text", "saved_pick"]


def insert(cursor, table, columns, rows):
    """Add rows to a table. The table and column names are fixed ones from this file."""
    places = ", ".join(["%s"] * len(columns))
    sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({places})"
    cursor.executemany(sql, [[row.get(column) for column in columns] for row in rows])


def read_files(files):
    """Every season's rows and explanations. Damaged files raise before anything changes."""
    rows, explanations = [], []
    for season in files.seasons():
        table, _ = files.load(season)  # the same checks the API makes
        saved = files.explanations(season)
        for row in table.astype(object).where(table.notna(), None).to_dict("records"):
            rows.append(row)
            entry = saved.get(row["game_id"])
            if isinstance(entry, dict) and isinstance(entry.get("text"), str):
                explanations.append(
                    {
                        "game_id": row["game_id"],
                        "season": season,
                        "text": entry["text"],
                        "saved_pick": Jsonb(entry.get("saved_pick")),
                    }
                )
    return rows, explanations


def load(url, files=None):
    """Rebuild the tables from the files. Returns how many games and explanations went in."""
    rows, explanations = read_files(files or Store())
    with connect(url) as connection, connection.cursor() as cursor:
        cursor.execute(SCHEMA.read_text(encoding="utf-8"))
        insert(cursor, "picks", PICKS, rows)
        insert(cursor, "results", RESULTS, rows)
        insert(cursor, "explanations", EXPLANATIONS, explanations)
    return len(rows), len(explanations)


def main():
    url = os.environ.get("DATABASE_URL")
    if not url:
        sys.exit("set DATABASE_URL to the database to load")
    games, explanations = load(url)
    print(f"loaded {games} games and {explanations} explanations")


if __name__ == "__main__":
    main()
