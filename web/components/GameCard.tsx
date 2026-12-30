import Image from "next/image";
import Link from "next/link";
import type { Game } from "@/lib/api";
import { chances, isTossUp, kickoffTime, kickoffWeekday, nickname, percent, teamName } from "@/lib/format";
import { TEAMS } from "@/lib/teams";

type Side = "away" | "home";

function TeamRow({ game, side }: { game: Game; side: Side }) {
  const code = game[`${side}_team`];
  const team = TEAMS[code];
  const picked = game.pick === code;

  return (
    <div className="flex items-center gap-3">
      <span className="h-9 w-1 rounded-full" style={{ backgroundColor: team?.color }} />
      {/* unoptimized: the browser loads the logo straight from ESPN */}
      {team && <Image src={team.logo} alt="" width={36} height={36} unoptimized />}
      <span
        title={game[`${side}_team_name`]}
        className={picked ? "font-semibold" : "text-muted"}
      >
        {nickname(game[`${side}_team_name`])}
      </span>
      {picked && (
        <span className="rounded bg-accent/15 px-1.5 py-0.5 text-xs font-semibold text-accent">
          PICK
        </span>
      )}
      <span className={`ml-auto text-xl tabular-nums ${picked ? "font-bold" : "text-muted"}`}>
        {game.status === "final" ? game[`${side}_score`] : `${chances(game)[side]}%`}
      </span>
    </div>
  );
}

export function GameCard({ game }: { game: Game }) {
  const final = game.status === "final";

  return (
    <Link
      href={`/games/${game.game_id}`}
      className={`block rounded-xl border bg-surface p-4 transition-colors hover:border-accent ${
        game.disagreement ? "border-disagree" : "border-border"
      }`}
    >
      <div className="mb-3 flex justify-between gap-2 text-sm text-muted">
        <span>
          {final ? "Final · " : ""}
          {kickoffWeekday(game.kickoff)}
          {!final && ` ${kickoffTime(game.kickoff)}`}
          {isTossUp(game) && " · Toss-up"}
        </span>
        {game.model_correct === true && <span className="text-correct">✓ Correct</span>}
        {game.model_correct === false && <span className="text-wrong">✗ Wrong</span>}
      </div>

      <div className="space-y-2">
        <TeamRow game={game} side="away" />
        <TeamRow game={game} side="home" />
      </div>

      <div className="mt-4 h-1.5 rounded-full bg-border">
        <div
          className="h-full rounded-full bg-accent"
          style={{ width: percent(game.confidence) }}
        />
      </div>

      <div className="mt-3 text-sm text-muted">
        {final && (
          <p>
            Model had {teamName(game, game.pick)} at {percent(game.confidence)}
          </p>
        )}
        <div className="flex justify-between gap-2">
          <span>Vegas: {game.vegas_pick ? teamName(game, game.vegas_pick) : "no favorite"}</span>
          {game.disagreement && <span className="shrink-0 text-disagree">Differs from Vegas</span>}
        </div>
      </div>
    </Link>
  );
}
