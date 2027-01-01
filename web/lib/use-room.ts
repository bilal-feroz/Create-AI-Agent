"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useEvents } from "@/components/events";
import { call, type Backup, type Lot, type Offer, type Persona, type Scenario, type Snapshot } from "./api";
import { playEvening } from "./autopilot";
import { TABS, type Room, type Tab } from "./room";
import { LIVE, PENDING, venueOf } from "./twin";
import { useOperation } from "./use-operation";
import { usePlans } from "./use-plans";

const PICTURE = "aftershow.picture";

/** Keeps what the parts of the control room share. `moving` tells whether the scene still plays something. */
export function useRoomState(): { room: Room; lot: Lot | undefined; closeLot: () => void; moving: (busy: boolean) => void } {
  const { session, snap, refresh } = useOperation();
  const events = useEvents();
  const plans = usePlans(events);
  const [people, setPeople] = useState<Persona[]>([]);
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [tab, show] = useState<Tab>("Operations");
  const [picked, pick] = useState<string | null>(null);
  const [lotId, openLot] = useState<string | null>(null);
  const [studio, setStudio] = useState(false);
  const [picture, keepPicture] = useState(false);
  const venue = venueOf(snap.operation.scenario);
  const scenario = scenarios.find((s) => s.key === venue);

  useEffect(() => {
    let gone = false;
    const load = async () => {
      try {
        const [cast, all] = await Promise.all([
          call<Persona[]>(null, `/demo/operations/${session.operation_id}/personas`),
          call<Scenario[]>(null, "/demo/scenarios"),
        ]);
        if (gone) return;
        setPeople(cast);
        setScenarios(all);
      } catch {
        if (!gone) setTimeout(load, 2000);
      }
    };
    void load();
    return () => {
      gone = true;
    };
  }, [session]);

  // The view is in the address, so it survives a reload and can be shared within the team.
  useEffect(() => {
    const view = new URLSearchParams(location.search).get("view");
    const asked = TABS.find((t) => t.toLowerCase() === view);
    if (asked) show(asked);
    keepPicture(localStorage.getItem(PICTURE) === "on" || !hasWebGL());
  }, []);
  const setTab = useCallback((next: Tab) => {
    show(next);
    history.replaceState(null, "", next === "Operations" ? location.pathname : `?view=${next.toLowerCase()}`);
  }, []);
  const setPicture = useCallback((on: boolean) => {
    keepPicture(on);
    localStorage.setItem(PICTURE, on ? "on" : "off");
  }, []);

  const planned = useRef(new Map<string, Backup[]>()).current;
  useEffect(() => {
    for (const { id } of snap.offers) {
      const ways = snap.backups.filter((b) => b.offer_id === id);
      if (ways.length) planned.set(id, ways);
    }
  }, [snap, planned]);

  const busy = useRef(false);
  const moving = useCallback((now: boolean) => {
    busy.current = now;
  }, []);

  const [line, say] = useState<string | null>(null);
  const [on, setOn] = useState(false);
  const [approval, setApproval] = useState<Offer | null>(null);
  const decide = useRef<(yes: boolean) => void>(() => undefined);
  const stop = useRef(false);
  const latest = useRef(snap);
  latest.current = snap;
  const cast = useRef({ people, scenario });
  cast.current = { people, scenario };
  const start = useCallback(async () => {
    setOn(true);
    setStudio(false);
    setTab("Operations");
    pick(null);
    stop.current = false;
    try {
      // Without the people nobody would answer, and the clock would run out. Over a slow line they come after the click.
      while (!cast.current.people.length || !cast.current.scenario) {
        if (stop.current) return;
        await new Promise((r) => setTimeout(r, 100));
      }
      await playEvening({
        fresh: async () => (await refresh()) ?? latest.current,
        token: session.token,
        ...cast.current,
        moving: () => busy.current,
        say,
        stopped: () => stop.current,
        approve: (offer) => {
          setApproval(offer);
          return new Promise((done) => (decide.current = done));
        },
      });
    } catch (e) {
      say(`Stopped: ${(e as Error).message}`);
      await new Promise((r) => setTimeout(r, 4000));
    } finally {
      setOn(false);
      setApproval(null);
      say(null);
    }
  }, [session, refresh, setTab]);

  // "Play it for me" on the start page opens the room with ?play.
  const ready = people.length > 0 && scenario !== undefined;
  const asked = useRef(false);
  useEffect(() => {
    if (!ready || asked.current || !new URLSearchParams(location.search).has("play")) return;
    asked.current = true;
    history.replaceState(null, "", location.pathname);
    const timer = setTimeout(() => void start(), 1800);
    return () => clearTimeout(timer);
  }, [ready, start]);

  const focus = useMemo(() => focusOf(snap, picked, scenario), [snap, picked, scenario]);
  const room = useMemo<Room>(
    () => ({
      venue, scenario, scenarios, people, events, plans, tab, setTab, focus, pick, openLot, planned,
      play: {
        on, line, approval,
        start: () => void start(),
        stop: () => {
          stop.current = true;
          decide.current(false);
        },
        decide: (yes) => {
          setApproval(null);
          decide.current(yes);
        },
      },
      studio: { open: studio, set: setStudio },
      settings: { picture, setPicture },
    }),
    [venue, scenario, scenarios, people, events, plans, tab, setTab, focus, planned, on, line, approval, start, studio, picture, setPicture],
  );
  return { room, lot: snap.lots.find((l) => l.id === lotId), closeLot: () => openLot(null), moving };
}

/** The lot to look at: the one someone chose, else the one that needs attention first. */
export function focusOf(snap: Snapshot, picked: string | null, scenario: Scenario | undefined): Lot | null {
  const lot = (id: string | undefined) => snap.lots.find((l) => l.id === id);
  const chosen = lot(picked ?? undefined);
  if (chosen) return chosen;
  const { state } = snap.operation;
  if (state === "DRAFT") return snap.lots.find((l) => l.code === scenario?.trouble.lot) ?? null;
  if (state !== "ACTIVE" && state !== "PAUSED") return null;
  const live = snap.offers.filter((o) => LIVE.includes(o.state));
  const shipped = (id: string) => snap.shipments.find((s) => s.offer_id === id);
  const replaced = live.find((o) => o.supersedes && PENDING.includes(o.state));
  const fell = snap.offers.findLast((o) => o.closed_at && !live.some((l) => l.lot_id === o.lot_id) && lot(o.lot_id)?.state === "ELIGIBLE_AVAILABLE");
  const pending = live.filter((o) => PENDING.includes(o.state)).sort((a, b) => a.expires_at.localeCompare(b.expires_at) || a.code.localeCompare(b.code, "en", { numeric: true }))[0];
  const waiting = live.filter((o) => !shipped(o.id)?.picked_up_at).sort((a, b) => a.pickup_start.localeCompare(b.pickup_start))[0];
  const road = live.filter((o) => !shipped(o.id)?.received_at).sort((a, b) => a.delivery_end.localeCompare(b.delivery_end))[0];
  // While a trip is due, the one that has to be confirmed now comes before a later pickup.
  const due = [waiting && { o: waiting, at: waiting.pickup_start }, road && { o: road, at: road.delivery_end }]
    .filter((x) => x !== undefined)
    .sort((a, b) => a.at.localeCompare(b.at))[0]?.o;
  return lot((replaced ?? fell ?? pending ?? due)?.lot_id) ?? lot(live.at(-1)?.lot_id) ?? null;
}

function hasWebGL(): boolean {
  try {
    return document.createElement("canvas").getContext("webgl2") !== null;
  } catch {
    return false;
  }
}
