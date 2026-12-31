-- The database is a copy of the committed files, so it is rebuilt from scratch on each load.
DROP TABLE IF EXISTS results, explanations, picks;

-- one row per game, with the same columns as picks/<season>.csv
CREATE TABLE picks (
    game_id text PRIMARY KEY,
    season integer NOT NULL,
    week integer NOT NULL,
    kickoff timestamptz NOT NULL,
    away_team text NOT NULL,
    home_team text NOT NULL,
    pick text NOT NULL,
    home_win_probability double precision NOT NULL,
    away_qb_id text,
    home_qb_id text,
    qb_uncertain boolean NOT NULL,
    spread_line double precision,
    made_at timestamptz NOT NULL,
    -- text, not jsonb: an explanation is shown only while these match character for character
    factors text,
    stats text
);

-- the scores are empty until the game is played
CREATE TABLE results (
    game_id text PRIMARY KEY REFERENCES picks,
    home_score integer,
    away_score integer
);

CREATE TABLE explanations (
    game_id text PRIMARY KEY REFERENCES picks,
    season integer NOT NULL,
    text text NOT NULL,
    saved_pick jsonb NOT NULL  -- the pick the text was written about
);
