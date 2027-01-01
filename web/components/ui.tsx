"use client";

import {
  CalendarCheck, ChevronRight, CircleCheck, CircleX, Clock, Search, TriangleAlert, Truck, type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { ApiError } from "@/lib/api";
import { word } from "@/lib/format";

/** Every icon in the app has this size and stroke. */
export const ICON = { size: 16, strokeWidth: 1.5, "aria-hidden": true } as const;

type Look = "primary" | "plain" | "danger";

const LOOKS: Record<Look, string> = {
  primary: "border-tape bg-tape text-ink enabled:hover:border-[#f2c500] enabled:hover:bg-[#f2c500]",
  plain: "border-ink/20 bg-card enabled:hover:bg-wash",
  danger: "border-bad/40 bg-card text-bad enabled:hover:bg-bad/5",
};

const SHAPE =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-control border px-4 py-2 font-medium md:min-h-9 md:py-1.5 " +
  "transition-[background-color,border-color,transform] enabled:active:scale-[0.98] " +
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
  className = "",
  children,
}: {
  href: string;
  look?: Look;
  newTab?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Link
      href={href}
      target={newTab ? "_blank" : undefined}
      rel={newTab ? "noopener" : undefined}
      prefetch={false}
      className={`${SHAPE} ${LOOKS[look]} ${className}`.replaceAll("enabled:", "")}
    >
      {children}
    </Link>
  );
}

/** A text link. Underlined, because there is no link colour. */
export const linkStyle = "font-medium underline decoration-edge underline-offset-4 hover:decoration-ink";

/** The freight tag of a lot. Grey when the lot goes nowhere. */
export function LotTag({ code, small, off }: { code: string; small?: boolean; off?: boolean }) {
  return <span className={`tag ${small ? "tag-small" : ""} ${off ? "tag-off" : ""}`}>{code}</span>;
}

export function Section({
  title,
  note,
  action,
  className = "",
  children,
}: {
  title: string;
  note?: ReactNode;
  action?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section aria-label={title} className={`mb-10 ${className}`}>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
        <div>
          <h2 className="text-lg font-medium">{title}</h2>
          {note && <p className="text-soft">{note}</p>}
        </div>
        {action && <div className="flex flex-wrap gap-3 max-sm:w-full has-[form]:w-full">{action}</div>}
      </div>
      {children}
    </section>
  );
}

/** Main content with a narrower column beside it on wide screens. The last section there may fill the height. */
export function Columns({ side, children }: { side: ReactNode; children: ReactNode }) {
  return (
    <div className="grid gap-x-8 xl:grid-cols-[minmax(0,1fr)_400px]">
      <div className="min-w-0">{children}</div>
      <div className="min-w-0 xl:flex xl:flex-col">{side}</div>
    </div>
  );
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`@container rounded-card border border-line bg-card p-5 ${className}`}>{children}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-card border border-dashed border-edge px-5 py-4 text-soft">{children}</p>;
}

export function Disclosure({ title, className = "", children }: { title: ReactNode; className?: string; children: ReactNode }) {
  return (
    <details className={`group ${className}`}>
      <summary className="flex min-h-11 cursor-pointer list-none items-center gap-2 font-medium md:min-h-10">
        <ChevronRight {...ICON} className="shrink-0 text-muted transition-transform group-open:rotate-90" />
        {title}
      </summary>
      {children}
    </details>
  );
}

/** Label and value pairs. Two columns when the card is wide enough. */
export function Facts({ items, columns = 2 }: { items: [string, ReactNode][]; columns?: 1 | 2 }) {
  return (
    <dl className={`grid gap-x-8 ${columns === 2 ? "@lg:grid-cols-2" : ""}`}>
      {items.map(([label, value]) => (
        <div key={label} className="flex justify-between gap-4 border-b border-line py-2">
          <dt className="shrink-0 text-soft">{label}</dt>
          <dd className="num min-w-0 text-right break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

const MARKS: [LucideIcon, string, string[]][] = [
  [CircleCheck, "text-good", ["REUSE_INTENT_VERIFIED", "REUSE_INSTALLED_VERIFIED", "COMPLETED", "RECEIPT_VERIFIED", "FULFILLED"]],
  [TriangleAlert, "text-bad", ["EXCEPTION", "REVIEW_REQUIRED"]],
  [
    CircleX,
    "text-muted",
    [
      "CANCELLED_PRE_PICKUP", "CANCELLED", "EXPIRED", "DECLINED", "SUPERSEDED", "WITHDRAWN", "EXCLUDED",
      "UNPLACED_AT_CLOSE", "RESOLVED",
    ],
  ],
  [Clock, "text-warn", ["PENDING_ACCEPTANCES", "HELD", "DRAFT", "DELIVERED_RECEIPT_PENDING", "DELIVERED_PENDING_RECEIPT"]],
  [Truck, "text-soft", ["PICKED_UP", "IN_CUSTODY"]],
  [Search, "text-soft", ["ELIGIBLE_AVAILABLE", "OPEN"]],
];

/** A state in words. The icon in front repeats the meaning by shape. */
export function State({ code, label }: { code: string; label?: string }) {
  const [Icon, tone] = MARKS.find(([, , codes]) => codes.includes(code)) ?? [CalendarCheck, "text-soft"];
  return (
    <span className="inline-flex items-start gap-2 font-medium">
      <Icon {...ICON} className={`mt-[3px] shrink-0 ${tone}`} />
      {label ?? word(code)}
    </span>
  );
}

export function Problem({ error }: { error: ApiError | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="mt-4 rounded-control border border-bad/40 bg-bad/5 px-4 py-3 text-bad">
      {error.message} <span className="font-mono text-xs">{error.code}</span>
    </p>
  );
}

export const inputStyle =
  "min-h-11 w-full rounded-control border border-edge bg-card px-3 py-2 transition-colors hover:border-ink disabled:bg-wash md:min-h-10";

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-sm text-soft">{hint}</span>}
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
    <label className="flex min-h-11 items-center gap-3 md:min-h-9">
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
