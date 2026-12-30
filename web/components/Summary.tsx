import { Tile } from "@/components/Tile";
import type { Game, SeasonRecord } from "@/lib/api";
import { isTossUp, TOSS_UP_BELOW } from "@/lib/format";

/** Three headline numbers: the season so far, then two about the week shown. */
export function Summary({ total, games }: { total: SeasonRecord["total"]; games: Game[] }) {
  const disagreements = games.filter((game) => game.disagreement).length;
  const tossUps = games.filter(isTossUp).length;

  return (
    <section aria-label="Summary" className="mb-8 grid gap-4 sm:grid-cols-3">
      <Tile
        label="Season Record"
        value={total.judged ? `${total.model_correct} of ${total.judged}` : "No results yet"}
        note={
          total.judged
            ? `Vegas favorite: ${total.vegas_correct} of ${total.judged}`
            : "Fills in as games finish"
        }
      />
      <Tile
        label="Toss-Ups"
        value={`${tossUps} of ${games.length}`}
        note={`Picks under ${TOSS_UP_BELOW}%`}
      />
      <Tile
        label="Disagreements With Vegas"
        value={`${disagreements} of ${games.length}`}
        note="Games where the picks differ"
      />
    </section>
  );
}
