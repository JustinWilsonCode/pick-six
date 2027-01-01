import type { Game } from "@/lib/api";

/** 0.707 -> "71%" */
export function percent(chance: number): string {
  return `${Math.round(chance * 100)}%`;
}

/**
 * Each team's chance as a whole percent. The pick's is rounded once and the other team
 * gets the rest, so the two always add up to 100.
 */
export function chances(game: Game): { away: number; home: number } {
  const pick = Math.round(game.confidence * 100);
  const home = game.pick === game.home_team ? pick : 100 - pick;
  return { away: 100 - home, home };
}

export const TOSS_UP_BELOW = 55; // percent

/**
 * The model barely leans either way: a shown chance under TOSS_UP_BELOW, the same line at which the
 * written explanations call a game close to a toss-up.
 */
export function isTossUp(game: Game): boolean {
  return Math.round(game.confidence * 100) < TOSS_UP_BELOW;
}

const DAY = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  weekday: "long",
  month: "short",
  day: "numeric",
});
const TIME = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  hour: "numeric",
  minute: "2-digit",
});

/** The day of a kickoff in Eastern time, such as "Thursday, Dec 31". */
export function kickoffDay(kickoff: string): string {
  return DAY.format(new Date(kickoff));
}

const WEEKDAY = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  weekday: "short",
});

/** A kickoff's short day in Eastern time, such as "Thu". */
export function kickoffWeekday(kickoff: string): string {
  return WEEKDAY.format(new Date(kickoff));
}

/** The time of a kickoff in Eastern time, such as "8:15 PM ET". */
export function kickoffTime(kickoff: string): string {
  return `${TIME.format(new Date(kickoff))} ET`;
}

/** "Jacksonville Jaguars" -> "Jaguars". Every team's nickname is one word. */
export function nickname(teamName: string): string {
  return teamName.slice(teamName.lastIndexOf(" ") + 1);
}

// the weeks after an 18-week season, as NFLverse numbers them
const PLAYOFF_ROUNDS: Record<number, string> = {
  19: "Wild Card",
  20: "Divisional Round",
  21: "Conference Championship",
  22: "Super Bowl",
};

/** 17 -> "Week 17", 22 -> "Super Bowl" */
export function weekName(week: number): string {
  return PLAYOFF_ROUNDS[week] ?? `Week ${week}`;
}

/** The nickname of the team in this game that has this code. */
export function teamName(game: Game, code: string | null): string {
  return nickname(code === game.home_team ? game.home_team_name : game.away_team_name);
}
