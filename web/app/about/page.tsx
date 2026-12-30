import type { Metadata } from "next";
import { Section } from "@/components/Section";

export const metadata: Metadata = { title: "About · Pick Six" };

const REPOSITORY = "https://github.com/JustinWilsonCode/pick-six";

export default function AboutPage() {
  return (
    <div className="space-y-4">
      <h1 className="text-3xl font-bold tracking-tight">About Pick Six</h1>
      <p className="text-muted">
        A model picks the winner of each NFL game, and each pick is checked against the Vegas
        favorite.
      </p>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="How A Pick Is Made">
          <div className="space-y-3 leading-relaxed">
            <p>
              A logistic regression model looks at what was known before kickoff: each team&apos;s
              strength rating, record, recent scoring and play-by-play stats, the starting
              quarterbacks, rest days and home field. Each season&apos;s picks come from a model
              that learned from all the seasons before it, back to 1999.
            </p>
            <p>The point spread is never one of its inputs, so its pick is a separate opinion.</p>
            <p>
              Claude then puts the reasons into a few sentences. It explains the pick; it
              doesn&apos;t make it.
            </p>
            <p>A pick can change until its game kicks off. After that it is locked.</p>
          </div>
        </Section>

        <Section title="How Well It Does">
          <div className="space-y-3 leading-relaxed">
            <p>
              We tested this approach on 1,004 games held back from training (2023 to November
              2026):
            </p>
            <table className="w-full text-left text-sm tabular-nums [&_td]:py-2 [&_th]:py-2">
              <thead>
                <tr className="border-b border-border text-muted">
                  <th className="font-normal">
                    <span className="sr-only">Picker</span>
                  </th>
                  <th className="font-normal">Accuracy</th>
                  <th className="font-normal">Log Loss</th>
                  <th className="font-normal">Brier Score</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-border">
                  <td>This Model</td>
                  <td>64.0%</td>
                  <td>0.6226</td>
                  <td>0.2172</td>
                </tr>
                <tr>
                  <td>Vegas Favorite</td>
                  <td>68.0%</td>
                  <td>–</td>
                  <td>–</td>
                </tr>
              </tbody>
            </table>
            <p>
              <strong>The model does not beat Vegas.</strong> Log loss and Brier score measure how
              good its percentages are; lower is better.
            </p>
          </div>
        </Section>
      </div>

      <Section title="What It Doesn't Know">
        <div className="space-y-3 leading-relaxed">
          <ul className="list-disc space-y-2 pl-5">
            <li>Injuries, apart from who starts at quarterback.</li>
            <li>
              The test used the quarterbacks who actually started. Upcoming games rely on a listed
              or guessed starter, so live results may be worse.
            </li>
            <li>
              Home teams have won less often in recent years, and the model likely still gives home
              field a bit too much weight.
            </li>
          </ul>
          <p>These picks are for interest, not betting.</p>
        </div>
      </Section>

      <p className="text-sm text-muted">
        Data from NFLverse. The code is on{" "}
        <a href={REPOSITORY} className="text-accent">
          GitHub
        </a>
        .
      </p>
    </div>
  );
}
