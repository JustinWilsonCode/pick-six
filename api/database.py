"""Reads the saved picks from Postgres instead of the files."""

import pandas as pd
import psycopg

from api.store import NotReady, Store

# pandas needs these as numbers even when every value is empty
NUMBERS = ["home_win_probability", "spread_line", "home_score", "away_score"]


def connect(url):
    """A connection that commits when its `with` block ends, or undoes it all on an error."""
    # times come back in Eastern, the way the picks file writes them
    return psycopg.connect(url, connect_timeout=5, options="-c timezone=America/New_York")


class DatabaseStore(Store):
    """A Store that reads the tables in schema.sql. Scoring and checking are Store's own."""

    def __init__(self, url):
        self.url = url

    def query(self, sql, values=()):
        """The column names and rows a SELECT returns."""
        try:
            with connect(self.url) as connection:
                cursor = connection.execute(sql, values)
                return [column.name for column in cursor.description], cursor.fetchall()
        except psycopg.Error as error:
            raise NotReady("the database can't be read") from error

    def table(self, sql, values=()):
        columns, rows = self.query(sql, values)
        table = pd.DataFrame(rows, columns=columns)
        return table.astype({name: float for name in NUMBERS if name in columns})

    def seasons(self):
        _, rows = self.query("SELECT DISTINCT season FROM picks ORDER BY season")
        if not rows:
            raise NotReady("no saved picks")
        return [season for (season,) in rows]

    def read_picks(self, season):
        return self.table("SELECT * FROM picks WHERE season = %s", (season,))

    def read_scores(self):
        return self.table("SELECT game_id, home_score, away_score FROM results")

    def explanations(self, season):
        sql = "SELECT game_id, text, saved_pick FROM explanations WHERE season = %s"
        try:
            _, rows = self.query(sql, (season,))
        except NotReady:
            return {}  # they are extra, so a problem only hides them
        return {game_id: {"text": text, "saved_pick": pick} for game_id, text, pick in rows}
