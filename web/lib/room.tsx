"use client";

import { createContext, useContext } from "react";
import type { Backup, Event, Lot, Offer, Persona, Scenario } from "./api";
import type { VenueKey } from "./twin";
import type { Looked } from "./use-plans";

export const TABS = ["Operations", "Materials", "Evidence", "Costs", "Stress test", "History"] as const;
export type Tab = (typeof TABS)[number];

/** What the parts of the control room share. */
export type Room = {
  venue: VenueKey;
  scenario: Scenario | undefined;
  scenarios: Scenario[];
  people: Persona[];
  events: Event[];
  plans: Looked[];
  tab: Tab;
  setTab: (tab: Tab) => void;
  /** The lot that the scene, the card and the timeline point at. */
  focus: Lot | null;
  pick: (lotId: string | null) => void;
  /** Opens everything recorded about a lot. */
  openLot: (lotId: string) => void;
  /** What the agent had ready for each trip, kept after the trip is gone. By offer. */
  planned: ReadonlyMap<string, Backup[]>;
  play: {
    on: boolean;
    line: string | null;
    start: () => void;
    stop: () => void;
    /** A cost that only a person may approve. The film waits for it. */
    approval: Offer | null;
    decide: (yes: boolean) => void;
  };
  studio: { open: boolean; set: (open: boolean) => void };
  settings: Settings;
};

export type Settings = { picture: boolean; setPicture: (picture: boolean) => void };

export const RoomContext = createContext<Room | null>(null);

export function useRoom(): Room {
  const value = useContext(RoomContext);
  if (!value) throw new Error("useRoom is only available inside the control room");
  return value;
}

/** The small picture of a lot. Lots that came in during the demo share one of packed boxes. */
export function lotPicture(venue: VenueKey, code: string, known: readonly string[] | undefined): string {
  return known?.includes(code) ? `/venues/lots/${venue}-${code}.webp` : "/venues/lots/new.webp";
}

/** Lots in the order they stand in the venue, later ones at the end. */
export function inOrder<T extends { code: string }>(lots: T[], venue: VenueKey): T[] {
  const at = (l: T) => (DRAWN[venue].indexOf(l.code) + 99) % 99;
  return [...lots].sort((a, b) => at(a) - at(b));
}

export const DRAWN: Record<VenueKey, readonly string[]> = {
  hall: ["P", "S", "T", "C", "X"],
  stage: ["W", "B", "L", "G", "X"],
  ballroom: ["R", "H", "K", "W", "X"],
  majlis: ["W", "M", "R", "K", "X"],
};
