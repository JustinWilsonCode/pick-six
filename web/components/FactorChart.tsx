import type { Factor, Game } from "@/lib/api";
import { factorBars } from "@/lib/factors";
import { teamName } from "@/lib/format";

/** A bar for each factor, pointing left to the away team or right to the home team. */
export function FactorChart({ game, factors }: { game: Game; factors: Factor[] }) {
  const bars = factorBars(factors);
  if (!bars.length) return <p className="text-muted">No factor was large enough to chart.</p>;

  return (
    <>
      <div className="mb-3 flex justify-between text-sm text-muted">
        <span>← {teamName(game, game.away_team)}</span>
        <span>{teamName(game, game.home_team)} →</span>
      </div>
      <ul className="space-y-3">
        {bars.map((bar) => {
          const home = bar.favors === game.home_team;
          return (
            <li key={bar.label}>
              <p className="mb-1 text-center text-sm">
                {bar.label}
                <span className="text-muted">
                  {" "}
                  · {bar.strength}, favors {teamName(game, bar.favors)}
                </span>
              </p>
              {/* the bar starts in the middle and grows toward the team it favors */}
              <div className="relative h-2 rounded-full bg-border/50" aria-hidden="true">
                <div
                  className={`absolute h-full ${home ? "rounded-r-full" : "rounded-l-full"} ${
                    bar.favors === game.pick ? "bg-accent" : "bg-muted"
                  }`}
                  style={{ [home ? "left" : "right"]: "50%", width: `${bar.length * 50}%` }}
                />
              </div>
            </li>
          );
        })}
      </ul>
      <p className="mt-4 text-sm text-muted">
        Blue bars favor the pick and gray bars favor the other team. Only the biggest factors
        are shown, so the explanation may mention others.
      </p>
    </>
  );
}
