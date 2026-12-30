import type { Game, TeamStats } from "@/lib/api";
import { teamName } from "@/lib/format";

const ROWS: [string, (team: TeamStats) => string][] = [
  ["Record", (team) => team.record],
  ["Elo rating", (team) => `${team.elo_rating} (${team.elo_rank})`],
  ["Points per game, last 5", (team) => team.points_per_game_last_5.toFixed(1)],
  ["Points allowed, last 5", (team) => team.points_allowed_per_game_last_5.toFixed(1)],
  ["Quarterback", (team) => team.quarterback ?? "Not confirmed"],
  ["Quarterback rank", (team) => team.quarterback_rank ?? "–"],
];

type Props = { game: Game; stats: { home: TeamStats; away: TeamStats } };

export function TeamComparison({ game, stats }: Props) {
  return (
    <>
      <table className="w-full table-fixed text-sm">
        <thead>
          <tr className="border-b border-border">
            <th className="py-2 text-left font-semibold">{teamName(game, game.away_team)}</th>
            <th className="w-2/5 py-2">
              <span className="sr-only">Statistic</span>
            </th>
            <th className="py-2 text-right font-semibold">{teamName(game, game.home_team)}</th>
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([label, value]) => (
            <tr key={label} className="border-b border-border last:border-0">
              <td className="py-2">{value(stats.away)}</td>
              <th scope="row" className="px-2 py-2 text-center font-normal text-muted">
                {label}
              </th>
              <td className="py-2 text-right">{value(stats.home)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-4 text-sm text-muted">
        Numbers as they stood before the game. Ranks are among the teams playing that week,
        and the quarterback rank is this model&apos;s own rating.
      </p>
    </>
  );
}
