import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Page not found · Pick Six" };

/** Shown for any address the site doesn't have. */
export default function NotFound() {
  return (
    <div className="py-16 text-center">
      <h1 className="text-3xl font-bold tracking-tight">Page Not Found</h1>
      <p className="mt-2 text-muted">
        There&apos;s nothing at this address.{" "}
        <Link href="/" className="text-accent">
          See this week&apos;s picks
        </Link>
      </p>
    </div>
  );
}
