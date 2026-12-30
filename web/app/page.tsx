import Link from "next/link";
import { GameCard } from "@/components/GameCard";
import { Summary } from "@/components/Summary";
import { type Game, type GameList, getApi, type SeasonRecord } from "@/lib/api";
import { kickoffDay } from "@/lib/format";

function Message({ text }: { text: string }) {
  return <p className="py-16 text-center text-muted">{text}</p>;
}

/** The games under each day's name. They arrive in kickoff order. */
function byDay(games: Game[]) {
  const days = new Map<string, Game[]>();
  for (const game of games) {
    const day = kickoffDay(game.kickoff);
    days.set(day, [...(days.get(day) ?? []), game]);
  }
  return [...days];
}

export default async function Home({ searchParams }: PageProps<"/">) {
  const { week } = await searchParams;

  const record = await getApi<SeasonRecord>("/api/v1/record");
  if (!record) return <Message text="Picks aren't available right now. Try again shortly." />;

  const weeks = record.weeks.map((saved) => saved.week);
  const chosen = week === undefined ? Math.max(...weeks) : Number(week);
  if (!weeks.includes(chosen)) return <Message text="There are no picks for that week." />;

  const list = await getApi<GameList>(`/api/v1/games?week=${chosen}`);
  if (!list) return <Message text="Picks aren't available right now. Try again shortly." />;

  return (
    <>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Week {list.week} picks</h1>
          <p className="mt-1 text-muted">
            A model&apos;s NFL picks for the {list.season} season, checked against the Vegas favorite.
          </p>
        </div>
        {weeks.length > 1 && (
          <nav aria-label="Week" className="flex flex-wrap gap-2">
            {weeks.map((number) => (
              <Link
                key={number}
                href={`/?week=${number}`}
                aria-current={number === list.week ? "page" : undefined}
                className={`rounded-lg border px-3 py-1 text-sm ${
                  number === list.week ? "border-accent text-accent" : "border-border text-muted"
                }`}
              >
                Week {number}
              </Link>
            ))}
          </nav>
        )}
      </div>
      <Summary total={record.total} games={list.games} />
      {byDay(list.games).map(([day, games]) => (
        <section key={day} className="mb-8">
          <h2 className="mb-3 text-lg font-semibold">{day}</h2>
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {games.map((game) => (
              <GameCard key={game.game_id} game={game} />
            ))}
          </div>
        </section>
      ))}
    </>
  );
}
