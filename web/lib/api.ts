import type { components } from "./api-types";

type Schemas = components["schemas"];
export type Snapshot = Schemas["Snapshot"];
export type Lot = Schemas["LotView"];
export type Demand = Schemas["DemandView"];
export type Slot = Schemas["SlotView"];
export type Offer = Schemas["OfferView"];
export type Backup = Schemas["BackupView"];
export type DeadlineTrip = Schemas["DeadlineTrip"];
export type Shipment = Schemas["ShipmentView"];
export type Ask = Schemas["AskView"];
export type Case = Schemas["CaseView"];
export type Message = Schemas["MessageView"];
export type Event = Schemas["EventView"];
export type Plan = Schemas["PlanView"];
export type Candidate = Schemas["CandidateView"];
export type Submission = Schemas["SubmissionView"];
export type Metrics = Schemas["Metrics"];
export type Persona = Schemas["Persona"];
export type Example = Schemas["Example"];
export type Scenario = Schemas["Scenario"];
export type Policy = Schemas["PolicyView"];
export type Evening = Schemas["EveningView"];
export type Evenings = Schemas["EveningsView"];
export type Ack = Schemas["Ack"];

/** `joined` is set for someone who came in by scanning a code. */
export type Session = Schemas["SessionView"] & { operation_id: string; joined?: boolean };

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: Record<string, unknown> = {},
  ) {
    super(message);
  }
}

/** Browsers only offer randomUUID on https and localhost, and a demo may run on a plain address in a local network. */
export function newKey(): string {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
}

/** One request. Writes carry a key, so sending the same one twice cannot act twice. */
export async function call<T>(token: string | null, path: string, body?: unknown, key?: string): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.authorization = `Bearer ${token}`;
  if (body !== undefined) {
    headers["content-type"] = "application/json";
    headers["idempotency-key"] = key ?? newKey();
  }
  let answer: Response;
  try {
    answer = await fetch(`/api${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new ApiError(0, "OFFLINE", "No connection to the server. Trying again.");
  }
  const data = await answer.json().catch(() => null);
  if (!answer.ok) {
    throw new ApiError(answer.status, data?.code ?? "ERROR", data?.message ?? "Something went wrong", data?.details);
  }
  return data as T;
}

export async function signIn(operationId: string, handle: string): Promise<Session> {
  const session = await call<Schemas["SessionView"]>(null, "/auth/demo-login", { operation_id: operationId, handle });
  return { ...session, operation_id: operationId };
}

/** Kept per browser tab, so each tab can be a different person. */
const KEY = "aftershow.session";

export const sessions = {
  read(): Session | null {
    const text = sessionStorage.getItem(KEY);
    return text ? (JSON.parse(text) as Session) : null;
  },
  save(session: Session) {
    sessionStorage.setItem(KEY, JSON.stringify(session));
  },
  clear() {
    sessionStorage.removeItem(KEY);
  },
};

export function homeOf(role: string, operationId: string): string {
  return role === "coordinator" ? `/operations/${operationId}` : role === "reviewer" ? "/review" : `/${role}`;
}

export function enterLink(operationId: string, handle: string): string {
  return `/enter?${new URLSearchParams({ op: operationId, as: handle })}`;
}
