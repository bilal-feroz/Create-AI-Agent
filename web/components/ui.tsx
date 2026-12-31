"use client";

import Link from "next/link";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { ApiError } from "@/lib/api";
import { word } from "@/lib/format";

type Look = "primary" | "plain" | "danger";

const LOOKS: Record<Look, string> = {
  primary: "bg-ink text-white border-ink enabled:hover:bg-[#2c323b]",
  plain: "bg-card text-ink border-[#9aa1ac] enabled:hover:bg-wash",
  danger: "bg-card text-bad border-bad enabled:hover:bg-[#fbeceb]",
};

const SHAPE =
  "inline-flex min-h-11 items-center justify-center rounded-box border px-4 py-2 text-[15px] font-medium " +
  "disabled:cursor-not-allowed disabled:border-line disabled:bg-wash disabled:text-soft";

export function Button({
  look = "plain",
  busy,
  children,
  className = "",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { look?: Look; busy?: boolean }) {
  return (
    <button type="button" {...rest} disabled={busy || rest.disabled} className={`${SHAPE} ${LOOKS[look]} ${className}`}>
      {busy ? "Sending…" : children}
    </button>
  );
}

export function LinkButton({
  href,
  look = "plain",
  newTab,
  children,
}: {
  href: string;
  look?: Look;
  newTab?: boolean;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      target={newTab ? "_blank" : undefined}
      rel={newTab ? "noopener" : undefined}
      prefetch={false}
      className={`${SHAPE} ${LOOKS[look].replace("enabled:", "")}`}
    >
      {children}
    </Link>
  );
}

export function Section({
  title,
  note,
  action,
  children,
}: {
  title: string;
  note?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section aria-label={title} className="mb-8">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
        <div>
          <h2 className="text-lg font-semibold">{title}</h2>
          {note && <p className="text-soft">{note}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-box border border-line bg-card p-4 ${className}`}>{children}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-box border border-dashed border-[#aeb4be] px-4 py-5 text-soft">{children}</p>;
}

/** Label and value pairs. */
export function Facts({ items, columns = 2 }: { items: [string, ReactNode][]; columns?: 1 | 2 }) {
  return (
    <dl className={`grid gap-x-6 gap-y-2 ${columns === 2 ? "sm:grid-cols-2" : ""}`}>
      {items.map(([label, value]) => (
        <div key={label} className="flex justify-between gap-4 border-b border-wash pb-1.5">
          <dt className="shrink-0 text-soft">{label}</dt>
          <dd className="num min-w-0 text-right font-medium break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

const GOOD = ["REUSE_INTENT_VERIFIED", "REUSE_INSTALLED_VERIFIED", "COMPLETED", "RECEIPT_VERIFIED", "FULFILLED"];
const BAD = ["EXCEPTION", "REVIEW_REQUIRED"];
const OFF = [
  "CANCELLED_PRE_PICKUP", "CANCELLED", "EXPIRED", "DECLINED", "SUPERSEDED", "WITHDRAWN", "EXCLUDED",
  "UNPLACED_AT_CLOSE", "RESOLVED",
];
const WAITING = ["PENDING_ACCEPTANCES", "HELD", "DELIVERED_RECEIPT_PENDING", "DELIVERED_PENDING_RECEIPT"];

/** A state in words. The mark in front repeats the meaning by shape. */
export function State({ code, label }: { code: string; label?: string }) {
  const [mark, tone] = GOOD.includes(code)
    ? ["✓", "text-good"]
    : BAD.includes(code)
      ? ["!", "text-bad"]
      : OFF.includes(code)
        ? ["×", "text-soft"]
        : WAITING.includes(code)
          ? ["…", "text-warn"]
          : ["●", "text-accent"];
  return (
    <span className="inline-flex items-baseline gap-1.5 font-medium">
      <span aria-hidden className={`${tone} w-3 text-center font-semibold`}>
        {mark}
      </span>
      {label ?? word(code)}
    </span>
  );
}

export function Problem({ error }: { error: ApiError | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="mt-3 rounded-box border border-bad bg-[#fbeceb] px-3 py-2 text-bad">
      {error.message}
      <span className="ml-2 font-mono text-[13px]">{error.code}</span>
    </p>
  );
}

export const inputStyle =
  "min-h-11 w-full rounded-box border border-[#8b93a0] bg-card px-3 py-2 text-[15px] disabled:bg-wash";

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[13.5px] text-soft">{hint}</span>}
    </label>
  );
}

export function Check({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (value: boolean) => void;
}) {
  return (
    <label className="flex min-h-11 items-center gap-3">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="size-5 shrink-0 accent-ink"
      />
      <span>{label}</span>
    </label>
  );
}
