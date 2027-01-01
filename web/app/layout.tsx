import type { Metadata, Viewport } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { linkStyle } from "@/components/ui";
import "./globals.css";

export const metadata: Metadata = {
  title: "AFTERSHOW",
  description: "Finds a verified next use for exhibition material before clearance",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-svh flex-col">
        <div className="flex-1">{children}</div>
        <footer className="mx-auto flex w-full max-w-[1440px] flex-wrap items-center gap-x-6 px-4 py-4 text-sm text-soft sm:px-6 lg:px-8">
          <span>Demo with made-up companies and people</span>
          <Link href="/privacy" className={`${linkStyle} inline-flex min-h-11 items-center md:min-h-8`}>
            What this demo stores
          </Link>
        </footer>
      </body>
    </html>
  );
}
