import type { Game, SeasonRecord } from "@/lib/api";
import { isTossUp, TOSS_UP_BELOW } from "@/lib/format";

function Tile({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="rounded-xl border border-border bg-surface p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-2xl font-bold tracking-tight">{value}</p>
      <p className="mt-1 text-sm text-muted">{note}</p>
    </div>
  );
}

/** Three headline numbers: the season so far, then two about the week shown. */
export function Summary({ total, games }: { total: SeasonRecord["total"]; games: Game[] }) {
  const disagreements = games.filter((game) => game.disagreement).length;
  const tossUps = games.filter(isTossUp).length;

  return (
    <section aria-label="Summary" className="mb-8 grid gap-4 sm:grid-cols-3">
      <Tile
        label="Season record"
        value={total.judged ? `${total.model_correct} of ${total.judged}` : "No results yet"}
        note={
          total.judged
            ? `Vegas favorite: ${total.vegas_correct} of ${total.judged}`
            : "Fills in as games finish"
        }
      />
      <Tile
        label="Toss-ups"
        value={`${tossUps} of ${games.length}`}
        note={`Picks under ${TOSS_UP_BELOW}%`}
      />
      <Tile
        label="Disagreements with Vegas"
        value={`${disagreements} of ${games.length}`}
        note="Games where the picks differ"
      />
    </section>
  );
}
