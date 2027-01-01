"use client";

import { Maximize, Minus, Plus } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import dynamic from "next/dynamic";
import { Component, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { minutesBetween } from "@/lib/format";
import { useRoom } from "@/lib/room";
import { ENDED, twinOf, type VenuePage } from "@/lib/twin";
import { useOperation } from "@/lib/use-operation";
import type { Look } from "../twin/camera";
import { LotPin, TruckTag } from "./labels";
import { Approval, OnTheRoad, Talk } from "./overlays";
import { Poster } from "./poster";

const Scene = dynamic(() => import("../twin/scene"), { ssr: false });

/** The venue as it is now. Everything that moves here comes from the records of the operation. */
export function TwinCard({ hidden, moving }: { hidden: boolean; moving: (busy: boolean) => void }) {
  const { snap } = useOperation();
  const { venue, scenario, focus, pick, openLot, play, settings } = useRoom();
  const page = useVenuePage(venue);
  const calm = useReducedMotion() ?? false;
  const [plan, setPlan] = useState(false);
  const [ready, setReady] = useState(false);
  const [broken, setBroken] = useState(false);
  const look = useRef<Look>(null);
  const { operation: op } = snap;
  const state = useMemo(() => (page ? twinOf(snap, venue, page) : null), [snap, venue, page]);
  const evening = minutesBetween(op.starts_at, op.now) / minutesBetween(op.starts_at, op.clearance_deadline);
  const flat = settings.picture || broken;
  const dark = page?.dark ?? false;
  const place = scenario?.place ?? "Venue";

  useEffect(() => {
    if (flat) moving(false);
  }, [flat, moving]);

  // Something fell through: everyone looks there for a moment.
  const ended = snap.offers.filter((o) => ENDED.includes(o.state));
  const known = useRef(ended.length);
  useEffect(() => {
    const fresh = ended.length > known.current ? [...ended].sort((a, b) => (a.closed_at ?? "").localeCompare(b.closed_at ?? "")).at(-1) : undefined;
    known.current = ended.length;
    const spot = state?.lots.find((l) => l.id === fresh?.lot_id)?.spot;
    if (spot && !calm) look.current?.visit([spot[0], spot[1]]);
    // Only a new cancellation counts.
  }, [ended.length]); // eslint-disable-line react-hooks/exhaustive-deps

  const click = useCallback((id: string) => (focus?.id === id ? openLot(id) : pick(id)), [focus?.id, openLot, pick]);
  const onReady = useCallback(() => setReady(true), []);
  const onError = useCallback(() => setBroken(true), []);

  return (
    <section
      aria-label={place}
      hidden={hidden}
      className={`blueprint @container relative isolate min-h-0 overflow-hidden rounded-card border border-line max-lg:h-[62vw] max-lg:min-h-[340px] ${dark ? "blueprint-dark text-white" : ""}`}
      style={{ backgroundColor: page?.background ?? "var(--color-wash)" }}
    >
      {page && state && (flat || !ready) && (
        <Poster
          venue={venue}
          page={page}
          pins={flat ? state.lots.map((l) => ({ lot: l, label: <LotPin lot={l} focus={focus?.id === l.id} onClick={() => click(l.id)} /> })) : []}
        />
      )}
      {page && state && !flat && (
        <Guard onError={onError}>
          <div className={`absolute inset-0 transition-opacity duration-500 ${ready ? "" : "opacity-0"}`}>
            <Scene
              venue={venue}
              page={page}
              state={state}
              evening={evening}
              focus={focus?.id ?? null}
              plan={plan}
              calm={calm}
              look={look}
              onPick={click}
              onBusy={moving}
              onReady={onReady}
              lotLabel={(id) => {
                const l = state.lots.find((x) => x.id === id);
                return l && <LotPin lot={l} focus={focus?.id === id} onClick={() => click(id)} />;
              }}
              truckLabel={(vehicle) => {
                const t = state.trucks.find((x) => x.vehicle === vehicle);
                return t && <TruckTag offer={t.offer} offers={snap.offers.filter((o) => o.vehicle === vehicle)} now={op.now} zone={op.timezone} />;
              }}
            />
          </div>
        </Guard>
      )}
      <div className="pointer-events-none absolute top-3 left-4 z-40 flex items-start gap-4">
        <h2 className="font-sign text-[32px] leading-9 font-bold">{place}</h2>
        {!flat && (
          <div role="group" aria-label="View of the venue" className="pointer-events-auto mt-0.5 flex overflow-hidden rounded-control border border-ink/30 bg-card text-ink">
            {[false, true].map((p) => (
              <button
                key={String(p)}
                type="button"
                aria-pressed={plan === p}
                onClick={() => setPlan(p)}
                className={`h-8 px-4 text-sm font-medium transition-colors ${plan === p ? "bg-tape" : "hover:bg-wash"}`}
              >
                {p ? "Plan" : "3D"}
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="pointer-events-none absolute inset-x-0 top-3 z-40 flex flex-col items-center gap-2 px-4 max-xl:top-14 xl:pl-[340px]">
        <AnimatePresence mode="wait">
          {play.on && play.line && (
            <motion.p
              key={play.line}
              role="status"
              initial={{ opacity: 0, y: -8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.25 }}
              className="max-w-[min(520px,90%)] rounded-control bg-ink px-4 py-2 text-center font-medium text-white"
            >
              {play.line}
            </motion.p>
          )}
        </AnimatePresence>
      </div>
      <div className="pointer-events-none absolute inset-x-0 bottom-4 z-50 flex justify-center px-4">
        <Talk />
      </div>
      <Approval />
      <OnTheRoad />
      {!flat && (
        <div className="absolute right-4 bottom-4 z-40 flex items-end gap-3 max-sm:right-auto max-sm:left-3 max-sm:flex-row-reverse">
          <North plan={plan} />
          <div className="flex flex-col gap-2 text-ink">
            <ViewButton label="Closer" onClick={() => look.current?.zoom(true)}>
              <Plus size={18} aria-hidden />
            </ViewButton>
            <ViewButton label="Further away" onClick={() => look.current?.zoom(false)}>
              <Minus size={18} aria-hidden />
            </ViewButton>
            <ViewButton label="Whole venue" onClick={() => look.current?.home()}>
              <Maximize size={16} aria-hidden />
            </ViewButton>
          </div>
        </div>
      )}
    </section>
  );
}

function ViewButton({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className="flex size-9 items-center justify-center rounded-control border border-ink/30 bg-card transition-colors hover:bg-wash"
    >
      {children}
    </button>
  );
}

function North({ plan }: { plan: boolean }) {
  return (
    <svg aria-hidden viewBox="0 0 24 40" className="mb-1 h-10 w-6 transition-transform duration-500" style={{ transform: plan ? "none" : "rotate(-32deg)" }}>
      <text x="12" y="10" textAnchor="middle" fontSize="11" fontWeight="600" fill="currentColor">
        N
      </text>
      <path d="M12 14l7 20-7-5-7 5z" fill="currentColor" />
    </svg>
  );
}

function useVenuePage(venue: string): VenuePage | null {
  const [page, setPage] = useState<VenuePage | null>(null);
  useEffect(() => {
    let gone = false;
    fetch(`/venues/${venue}/venue.json`)
      .then((r) => r.json())
      .then((p) => {
        if (!gone) setPage(p as VenuePage);
      })
      .catch(() => undefined);
    return () => {
      gone = true;
    };
  }, [venue]);
  return page;
}

/** Without WebGL, or when a 3D file does not load, the rendered picture takes over. */
class Guard extends Component<{ onError: () => void; children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  override componentDidCatch() {
    this.props.onError();
  }
  override render() {
    return this.state.failed ? null : this.props.children;
  }
}
