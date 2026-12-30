import type { Metadata } from "next";
import { Geist } from "next/font/google";
import Link from "next/link";
import "./globals.css";

const font = Geist({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "pick-six",
  description: "NFL picks from a model, compared with the Vegas favorite.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={font.className}>
      <body className="flex min-h-screen flex-col antialiased">
        <header className="border-b border-border">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4">
            <Link href="/" className="text-lg font-bold tracking-tight">
              pick-six
            </Link>
            <a
              href="https://github.com/JustinWilsonCode/pick-six"
              className="text-sm text-muted hover:text-text"
            >
              GitHub
            </a>
          </div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">{children}</main>
        <footer className="border-t border-border">
          <div className="mx-auto max-w-6xl px-4 py-6 text-sm text-muted">
            Picks are for interest, not betting. Not affiliated with or endorsed by the NFL; team
            names and logos belong to their owners.
          </div>
        </footer>
      </body>
    </html>
  );
}
