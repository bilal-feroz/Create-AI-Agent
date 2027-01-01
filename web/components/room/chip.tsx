import { Check, CircleX, Clock, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

const TONES = {
  wait: "bg-amber text-ink",
  good: "bg-good/12 text-[#0d6746]",
  bad: "bg-bad/10 text-bad",
  quiet: "bg-wash text-soft",
};
export type Tone = keyof typeof TONES;

const ICONS: Record<Tone, LucideIcon | null> = { wait: Clock, good: Check, bad: CircleX, quiet: null };

/** A state in one or two words. The icon repeats the colour. */
export function Chip({ tone, children }: { tone: Tone; children: ReactNode }) {
  const Icon = ICONS[tone];
  return (
    <span className={`inline-flex h-6 shrink-0 items-center gap-1.5 rounded-control px-2 text-sm font-medium whitespace-nowrap ${TONES[tone]}`}>
      {Icon && <Icon size={14} strokeWidth={2} aria-hidden />}
      {children}
    </span>
  );
}

const LOT: Record<string, [Tone, string]> = {
  ELIGIBLE_AVAILABLE: ["quiet", "Looking for a match"],
  HELD: ["wait", "Offered"],
  RESERVED: ["good", "Booked"],
  PICKED_UP: ["good", "On the road"],
  DELIVERED_RECEIPT_PENDING: ["wait", "Receipt pending"],
  REUSE_INTENT_VERIFIED: ["good", "Received"],
  REUSE_INSTALLED_VERIFIED: ["good", "Installed"],
  REVIEW_REQUIRED: ["wait", "Facts missing"],
  DRAFT: ["quiet", "Draft"],
  EXCLUDED: ["quiet", "Not allowed"],
  WITHDRAWN: ["quiet", "Withdrawn"],
  UNPLACED_AT_CLOSE: ["bad", "No next use"],
  EXCEPTION: ["bad", "Disputed"],
};

export function LotChip({ state }: { state: string }) {
  const [tone, label] = LOT[state] ?? ["quiet", state];
  return <Chip tone={tone}>{label}</Chip>;
}

const OFFER: Record<string, [Tone, string]> = {
  PENDING_ACCEPTANCES: ["wait", "Pending"],
  ACCEPTED_ALL: ["wait", "Booking"],
  COMMITTED: ["good", "Booked"],
  COMPLETED: ["good", "Completed"],
  EXPIRED: ["bad", "Expired"],
  DECLINED: ["bad", "Declined"],
  SUPERSEDED: ["quiet", "Replaced"],
  CANCELLED_PRE_PICKUP: ["bad", "Cancelled"],
};

export function OfferChip({ state }: { state: string }) {
  const [tone, label] = OFFER[state] ?? ["quiet", state];
  return <Chip tone={tone}>{label}</Chip>;
}

