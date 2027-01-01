import Image from "next/image";
import Link from "next/link";
import { FactorChart } from "@/components/FactorChart";
import { Section } from "@/components/Section";
import { TeamComparison } from "@/components/TeamComparison";
import { type GameDetail, getApi } from "@/lib/api";
import {
  chances,
  isTossUp,
  kickoffDay,
  kickoffTime,
  nickname,
  percent,
  teamName,
  weekName,
} from "@/lib/format";
import { TEAMS } from "@/lib/teams";

function Team({ game, side }: { game: GameDetail; side: "away" | "home" }) {
  const code = game[`${side}_team`];
  const team = TEAMS[code];
  const picked = game.pick === code;

  return (
    <div className="flex flex-col items-center gap-1 text-center">
      {team && <Image src={team.logo} alt="" width={72} height={72} unoptimized />}
      <p className="font-semibold">{nickname(game[`${side}_team_name`])}</p>
      <p className={`text-3xl tabular-nums ${picked ? "font-bold" : "text-muted"}`}>
        {game.status === "final" ? game[`${side}_score`] : `${chances(game)[side]}%`}
      </p>
      {/* kept in place for both teams, so the two columns line up */}
      <span
        className={`rounded bg-accent/15 px-1.5 py-0.5 text-xs font-semibold text-accent ${
          picked ? "" : "invisible"
        }`}
      >
        PICK
      </span>
    </div>
  );
}

/** "Bengals by 10.5". The spread is positive when the home team is favored. */
function vegasLine(game: GameDetail) {
  if (!game.vegas_pick || game.spread_line === null) return "no favorite";
  return `${teamName(game, game.vegas_pick)} by ${Math.abs(game.spread_line)}`;
}

export default async function GamePage({ params }: PageProps<"/games/[id]">) {
  const { id } = await params;
  const game = await getApi<GameDetail>(`/api/v1/games/${encodeURIComponent(id)}`);

  if (!game) {
    return (
      <p className="py-16 text-center text-muted">
        That game isn&apos;t available right now.{" "}
        <Link href="/" className="text-accent">
          See this week&apos;s picks
        </Link>
      </p>
    );
  }

  // the saved factors are what record that neither team is at home
  const neutral = game.factors?.some((factor) => factor.factor === "neutral site");

  return (
    <div className="space-y-4">
      <Link
        href={`/?week=${game.week}`}
        className="inline-block text-sm text-muted hover:text-text"
      >
        ← {weekName(game.week)}
      </Link>

      <section
        className={`rounded-xl border bg-surface p-5 ${
          game.disagreement ? "border-disagree" : "border-border"
        }`}
      >
        <h1 className="sr-only">
          {game.away_team_name} {neutral ? "vs" : "at"} {game.home_team_name}
        </h1>
        <p className="mb-4 text-center text-sm text-muted">
          {game.status === "final" ? "Final · " : ""}
          {kickoffDay(game.kickoff)} · {kickoffTime(game.kickoff)}
          {neutral && " · Neutral site"}
          {isTossUp(game) && " · Toss-up"}
        </p>
        <div className="grid grid-cols-2">
          <Team game={game} side="away" />
          <Team game={game} side="home" />
        </div>
        <div className="mt-4 space-y-1 text-center text-sm text-muted">
          {game.status === "final" && (
            <p>
              The model had {teamName(game, game.pick)} at {percent(game.confidence)}
              {game.model_correct === true && <span className="text-correct"> ✓ Correct</span>}
              {game.model_correct === false && <span className="text-wrong"> ✗ Wrong</span>}
            </p>
          )}
          <p>
            Vegas: {vegasLine(game)}
            {game.disagreement && <span className="text-disagree"> · Differs from the model</span>}
          </p>
          <p>Pick made {kickoffDay(game.made_at)}</p>
          {game.qb_uncertain && <p>A starting quarterback had to be guessed.</p>}
        </div>
      </section>

      {/* the two cards in the top row stretch to the same height */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="The Explanation">
          {game.explanation ? (
            <>
              <p className="leading-relaxed">{game.explanation}</p>
              <p className="mt-3 text-sm text-muted">
                Written by Claude from the model&apos;s numbers. It doesn&apos;t make the pick.
              </p>
            </>
          ) : (
            <p className="text-muted">No explanation for this pick yet.</p>
          )}
        </Section>
        <Section title="Why This Pick">
          {game.factors ? (
            <FactorChart game={game} factors={game.factors} />
          ) : (
            <p className="text-muted">The factors weren&apos;t saved for this pick.</p>
          )}
        </Section>
        <div className="lg:col-span-2">
          <Section title="Side By Side">
            {game.stats ? (
              <TeamComparison game={game} stats={game.stats} />
            ) : (
              <p className="text-muted">The team numbers weren&apos;t saved for this pick.</p>
            )}
          </Section>
        </div>
      </div>
    </div>
  );
}
