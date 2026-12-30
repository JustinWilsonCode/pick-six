// The shapes the pick-six API returns (see api/schemas.py) and how to ask for them.

export type Game = {
  game_id: string;
  season: number;
  week: number;
  kickoff: string;
  away_team: string;
  home_team: string;
  away_team_name: string;
  home_team_name: string;
  pick: string;
  confidence: number;
  home_win_probability: number;
  vegas_pick: string | null;
  disagreement: boolean;
  status: "pending" | "final";
  away_score: number | null;
  home_score: number | null;
  winner: string | null;
  model_correct: boolean | null;
  vegas_correct: boolean | null;
};

export type Factor = { factor: string; favors: string; push: number };

export type TeamStats = {
  record: string;
  elo_rating: number;
  elo_rank: string;
  points_per_game_last_5: number;
  points_allowed_per_game_last_5: number;
  quarterback: string | null;
  quarterback_rank: string | null;
};

export type GameDetail = Game & {
  spread_line: number | null;
  qb_uncertain: boolean;
  made_at: string;
  explanation: string | null;
  factors: Factor[] | null;
  stats: { home: TeamStats; away: TeamStats } | null;
};

export type GameList = { season: number; week: number; games: Game[] };

export type Totals = {
  picks: number;
  judged: number;
  model_correct: number;
  vegas_correct: number;
  model_brier: number | null;
  disagreements: number;
  disagreements_judged: number;
  model_correct_on_disagreements: number;
  vegas_correct_on_disagreements: number;
};

export type SeasonRecord = {
  season: number;
  total: Totals;
  weeks: (Totals & { week: number })[];
};

const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

/** The API's answer, or null if it can't be reached or has nothing to give. */
export async function getApi<T>(path: string): Promise<T | null> {
  try {
    // never cached, so a visitor sees the picks as they are now
    const response = await fetch(`${API_URL}${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    if (response.ok) return (await response.json()) as T;
    console.error(`API ${path}: status ${response.status}`); // server log only
    return null;
  } catch (error) {
    console.error(`API ${path}:`, error);
    return null;
  }
}
