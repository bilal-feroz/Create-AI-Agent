export const ZONE = "Asia/Dubai";

/** "claude-sonnet-5-6" as people write it. */
export function modelName(id: string | null | undefined): string {
  return id?.replace(/^claude-(\w)(\w*)-(\d+)-(\d+)$/, (_, a: string, rest: string, x, y) => `Claude ${a.toUpperCase()}${rest} ${x}.${y}`) ?? "the model";
}

export function clock(iso: string, zone = ZONE): string {
  return new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: zone }).format(new Date(iso));
}

export function day(iso: string, zone = ZONE): string {
  return new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: zone,
  }).format(new Date(iso));
}

export function aed(fils: number): string {
  const digits = fils % 100 ? 2 : 0;
  return `AED ${(fils / 100).toLocaleString("en", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
}

export const pieces = (n: number) => (n === 1 ? "1 piece" : `${n} pieces`);

export function kg(grams: number): string {
  return `${(grams / 1000).toLocaleString("en", { maximumFractionDigits: 1 })} kg`;
}

export function count(n: number, noun: string): string {
  return `${n} ${noun}${n === 1 ? "" : "s"}`;
}

export function span(minutes: number): string {
  const total = Math.max(0, Math.round(minutes));
  const hours = Math.floor(total / 60);
  const rest = total % 60;
  return hours ? `${hours} h${rest ? ` ${rest} min` : ""}` : `${rest} min`;
}

export function minutesBetween(from: string, to: string): number {
  return (Date.parse(to) - Date.parse(from)) / 60_000;
}

/** Never shows a negative time. */
export function untilText(now: string, then: string, past: string): string {
  const left = minutesBetween(now, then);
  return left > 0 ? `${span(left)} left` : past;
}

/** An instant as the value of a datetime-local input, in the operation's own zone. */
export function toInput(iso: string | null | undefined, zone = ZONE): string {
  if (!iso) return "";
  const text = new Intl.DateTimeFormat("sv-SE", {
    dateStyle: "short",
    timeStyle: "short",
    timeZone: zone,
  }).format(new Date(iso));
  return text.replace(" ", "T");
}

export function fromInput(value: string, zone = ZONE): string {
  const parts = new Intl.DateTimeFormat("en", { timeZone: zone, timeZoneName: "longOffset" }).formatToParts(
    new Date(`${value}:00Z`),
  );
  const offset = parts.find((p) => p.type === "timeZoneName")?.value.replace("GMT", "") || "+00:00";
  return `${value}:00${offset}`;
}

const WORDS: Record<string, string> = {
  // lots
  DRAFT: "Draft",
  REVIEW_REQUIRED: "Facts missing",
  ELIGIBLE_AVAILABLE: "Looking for a match",
  HELD: "Offered",
  RESERVED: "Booked",
  PICKED_UP: "With the carrier",
  DELIVERED_RECEIPT_PENDING: "Receipt pending",
  REUSE_INTENT_VERIFIED: "Received for reuse",
  REUSE_INSTALLED_VERIFIED: "Installed",
  EXCLUDED: "Excluded",
  WITHDRAWN: "Withdrawn",
  UNPLACED_AT_CLOSE: "Unplaced at close",
  EXCEPTION: "Disputed",
  // offers
  PENDING_ACCEPTANCES: "Waiting for answers",
  ACCEPTED_ALL: "Booking",
  COMMITTED: "Booked",
  COMPLETED: "Completed",
  EXPIRED: "Expired",
  DECLINED: "Declined",
  SUPERSEDED: "Replaced",
  CANCELLED_PRE_PICKUP: "Cancelled",
  // shipments
  READY_FOR_PICKUP: "Ready for pickup",
  IN_CUSTODY: "With the carrier",
  DELIVERED_PENDING_RECEIPT: "Receipt pending",
  RECEIPT_VERIFIED: "Received for reuse",
  // needs and slots
  OPEN: "Open",
  FULFILLED: "Fulfilled",
  CANCELLED: "Cancelled",
  // operation
  ACTIVE: "Running",
  PAUSED: "Paused",
  CLEARANCE_CLOSED: "Clearance closed",
  // values
  DISPLAY_PANEL_NONSTRUCTURAL: "Display panel, non-structural",
  FREESTANDING_FURNITURE: "Freestanding furniture",
  CARPET_TILE: "Carpet tile",
  DISPLAY_COUNTER: "Display counter",
  POWERED_SIGN: "Powered sign",
  STRUCTURAL_COMPONENT: "Structural component",
  // actors
  agent: "Agent action",
  system_timer: "System timer",
  participant: "Participant action",
  human_review: "Human review",
};

export function word(code: string | null | undefined): string {
  if (!code) return "Not given";
  return WORDS[code] ?? code.charAt(0).toUpperCase() + code.slice(1).toLowerCase().replaceAll("_", " ");
}
