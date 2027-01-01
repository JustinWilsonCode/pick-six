import type { Metadata } from "next";
import Link from "next/link";
import { Tile } from "@/components/Tile";
import { type Game, type GameList, getApi, type SeasonRecord, type Totals } from "@/lib/api";
import { nickname, percent, teamName, weekName } from "@/lib/format";

export const metadata: Metadata = { title: "Record · Pick Six" };

// built on each visit; without this Next.js would build it once, ahead of time
export const dynamic = "force-dynamic";

/** "10 of 16", or a dash before anything can be judged. */
function of(right: number, judged: number) {
  return judged ? `${right} of ${judged}` : "–";
}

function score(brier: number | null) {
  return brier === null ? "–" : brier.toFixed(3);
}

/** The games the model and Vegas split on, latest week first, or null if one can't load. */
async function disagreements(weeks: SeasonRecord["weeks"]): Promise<Game[] | null> {
  const lists = await Promise.all(
    weeks
      .filter((week) => week.disagreements)
      .reverse()
      .map((week) => getApi<GameList>(`/api/v1/games?week=${week.week}`)),
  );
  if (lists.includes(null)) return null;
  return lists.flatMap((list) => list!.games.filter((game) => game.disagreement));
}

function whoWasRight(game: Game) {
  if (game.status === "pending") return "Not played yet";
  if (game.winner === null) return "Tie";
  return game.model_correct ? "Model" : "Vegas";
}

function Tiles({ total }: { total: Totals }) {
  const none = "No results yet";
  return (
    <section aria-label="Season so far" className="mb-8 grid gap-4 sm:grid-cols-3">
      <Tile
        label="Model"
        value={total.judged ? of(total.model_correct, total.judged) : none}
        note={
          total.model_brier === null
            ? "Fills in as games finish"
            : `Brier score ${score(total.model_brier)} (lower is better)`
        }
      />
      <Tile
        label="Vegas Favorite"
        value={total.judged ? of(total.vegas_correct, total.judged) : none}
        note="On the same games"
      />
      <Tile
        label="When They Disagree"
        value={
          total.disagreements_judged
            ? `Model ${total.model_correct_on_disagreements}, Vegas ${total.vegas_correct_on_disagreements}`
            : none
        }
        note={
          total.disagreements
            ? `${total.disagreements_judged} of ${total.disagreements} such games decided`
            : "No disagreements so far"
        }
      />
    </section>
  );
}

const COLUMNS = ["Week", "Picks", "Model Right", "Vegas Right", "Brier Score", "Disagreements"];

function Table({ headings, children }: { headings: string[]; children: React.ReactNode }) {
  return (
    // scrolls sideways on a narrow screen instead of squashing the columns
    <div className="overflow-x-auto rounded-xl border border-border bg-surface">
      <table className="w-full whitespace-nowrap text-left text-sm">
        <thead>
          <tr className="border-b border-border text-muted">
            {headings.map((heading) => (
              <th key={heading} className="px-4 py-3 font-normal">
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border tabular-nums [&_td]:px-4 [&_td]:py-3">
          {children}
        </tbody>
      </table>
    </div>
  );
}

export default async function RecordPage() {
  const record = await getApi<SeasonRecord>("/api/v1/record");
  if (!record) {
    return (
      <p className="py-16 text-center text-muted">
        The record isn&apos;t available right now. Try again shortly.
      </p>
    );
  }
  const split = await disagreements(record.weeks);

  return (
    <>
      <h1 className="text-3xl font-bold tracking-tight">{record.season} Record</h1>
      <p className="mb-6 mt-1 text-muted">
        How the model&apos;s picks have done against the Vegas favorite. Ties and games with no
        favorite aren&apos;t counted as right or wrong.
      </p>

      <Tiles total={record.total} />

      <h2 className="mb-3 text-lg font-semibold">Week By Week</h2>
      <Table headings={COLUMNS}>
        {record.weeks.map((week) => (
          <tr key={week.week}>
            <td>
              <Link href={`/?week=${week.week}`} className="text-accent">
                {weekName(week.week)}
              </Link>
            </td>
            <td>{week.picks}</td>
            <td>{of(week.model_correct, week.judged)}</td>
            <td>{of(week.vegas_correct, week.judged)}</td>
            <td>{score(week.model_brier)}</td>
            <td>{week.disagreements}</td>
          </tr>
        ))}
      </Table>

      <h2 className="mb-3 mt-8 text-lg font-semibold">Where The Model And Vegas Differ</h2>
      {split === null && <p className="text-muted">The games couldn&apos;t be loaded.</p>}
      {split?.length === 0 && <p className="text-muted">No disagreements so far.</p>}
      {split && split.length > 0 && (
        <Table headings={["Week", "Game", "Model", "Vegas", "Who Was Right"]}>
          {split.map((game) => (
            <tr key={game.game_id}>
              <td>{weekName(game.week)}</td>
              <td>
                <Link href={`/games/${game.game_id}`} className="text-accent">
                  {nickname(game.away_team_name)} at {nickname(game.home_team_name)}
                </Link>
              </td>
              <td>
                {teamName(game, game.pick)} {percent(game.confidence)}
              </td>
              <td>{teamName(game, game.vegas_pick)}</td>
              <td>{whoWasRight(game)}</td>
            </tr>
          ))}
        </Table>
      )}
    </>
  );
}
