"use client"; // runs in the browser too, so it knows which page is open

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";

const PAGES = [
  { href: "/", label: "This Week" },
  { href: "/record", label: "Record" },
  { href: "/about", label: "About" },
];

export function Header() {
  const path = usePathname();
  // a game's page belongs to This Week
  const current = path.startsWith("/games/") ? "/" : path;

  return (
    <header className="border-b border-border">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3">
        <Link href="/" className="flex items-center gap-2 text-lg font-bold tracking-tight">
          <Image src="/icon.svg" alt="" width={28} height={28} unoptimized />
          {/* on the narrowest screens the mark stands alone */}
          <span className="max-[380px]:sr-only">Pick Six</span>
        </Link>
        <div className="flex items-center gap-3 text-sm sm:gap-5">
          <nav className="flex gap-3 sm:gap-5">
            {PAGES.map(({ href, label }) => (
              <Link
                key={href}
                href={href}
                aria-current={current === href ? "page" : undefined}
                className={`whitespace-nowrap border-b-2 py-1 ${
                  current === href
                    ? "border-accent text-text"
                    : "border-transparent text-muted hover:text-text"
                }`}
              >
                {label}
              </Link>
            ))}
          </nav>
          <a
            href="https://github.com/JustinWilsonCode/pick-six"
            aria-label="Code on GitHub"
            className="border-l border-border pl-3 text-muted hover:text-text sm:pl-5"
          >
            <svg viewBox="0 0 16 16" width="20" height="20" fill="currentColor" aria-hidden="true">
              <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
            </svg>
          </a>
        </div>
      </div>
    </header>
  );
}
