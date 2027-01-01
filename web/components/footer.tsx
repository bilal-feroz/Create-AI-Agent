"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { linkStyle } from "./ui";

/** The control room fills the window and keeps this link in its settings menu. */
export function Footer() {
  if (usePathname().startsWith("/operations/")) return null;
  return (
    <footer className="mx-auto flex w-full max-w-[1440px] flex-wrap items-center gap-x-6 px-4 py-4 text-sm text-soft sm:px-6 lg:px-8">
      <span>Demo with made-up companies and people</span>
      <Link href="/privacy" className={`${linkStyle} inline-flex min-h-11 items-center md:min-h-8`}>
        What this demo stores
      </Link>
    </footer>
  );
}
