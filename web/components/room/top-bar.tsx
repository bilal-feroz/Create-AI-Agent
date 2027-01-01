"use client";

import { Check, ChevronDown, Pause, Play, Settings as Gear, Square, Users } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { modelName } from "@/lib/format";
import { TABS, useRoom } from "@/lib/room";
import { useOpen } from "@/lib/use-open";
import { useOperation, useWrite } from "@/lib/use-operation";
import { Brand } from "../brand";
import { AgentLight } from "../screen";
import { ICON, Problem } from "../ui";
import { useEvening } from "./evening";

export function TopBar() {
  const { snap } = useOperation();
  const { tab, setTab, scenario, play, studio } = useRoom();
  const { operation: op, system } = snap;
  const needs = snap.cases.filter((c) => c.state === "OPEN").length;
  return (
    <header className="on-sign relative z-30 grid shrink-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 bg-sign px-4 text-white lg:px-5 xl:h-12 xl:grid-cols-[minmax(0,1fr)_auto_auto] min-[1440px]:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
      <div className="flex h-12 min-w-0 items-center gap-4 max-sm:gap-3">
        <Brand short />
        <span aria-hidden className="h-5 w-px bg-white/25 max-sm:hidden" />
        <Evenings label={scenario?.place ?? "Venue"} />
      </div>
      <nav aria-label="Views" className="flex h-full gap-1 overflow-x-auto max-xl:order-last max-xl:col-span-2 max-xl:-mx-4 max-xl:px-2">
        {TABS.map((t) => (
          <button
            key={t}
            type="button"
            aria-current={tab === t ? "page" : undefined}
            onClick={() => setTab(t)}
            className={`relative h-11 px-3 whitespace-nowrap transition-colors xl:h-12 ${tab === t ? "font-semibold" : "text-sign-soft hover:text-white"}`}
          >
            {t}
            {tab === t && <span aria-hidden className="absolute inset-x-2 bottom-1 h-[3px] bg-tape" />}
          </button>
        ))}
      </nav>
      <div className="flex min-w-0 items-center justify-end gap-3">
        {needs > 0 && <span className="text-sm whitespace-nowrap text-amber max-2xl:hidden">{needs === 1 ? "1 thing needs you" : `${needs} things need you`}</span>}
        <AgentLight snap={snap} className="max-sm:hidden" />
        <PauseButton />
        {play.on ? (
          <button type="button" onClick={play.stop} className="flex h-9 items-center gap-2 rounded-control bg-tape px-3 font-medium text-ink">
            <Square size={12} fill="currentColor" aria-hidden />
            Stop playing
          </button>
        ) : (
          <button
            type="button"
            aria-expanded={studio.open}
            onClick={() => studio.set(!studio.open)}
            className="flex h-9 items-center gap-2 rounded-control border border-white/50 px-3 whitespace-nowrap transition-colors hover:bg-sign-raised"
          >
            <Users {...ICON} />
            Play a person
          </button>
        )}
        <Menu label="Settings" button={<Gear size={20} strokeWidth={1.5} aria-hidden />}>
          <SettingsMenu />
        </Menu>
      </div>
      <p className="sr-only">
        {op.synthetic && "Synthetic scenario: no actual venue access or logistics booked."}{" "}
        {system.llm_mode === "live" ? `Messages read by ${modelName(system.llm_model)}` : "Messages read by fixed rules, no model"}
      </p>
    </header>
  );
}

/** One click stops the agent. Nothing new is offered, asked or booked until a person lets it go on. */
function PauseButton() {
  const { snap, session } = useOperation();
  const { play } = useRoom();
  const { send, busy } = useWrite();
  const { state } = snap.operation;
  if (play.on || (state !== "ACTIVE" && state !== "PAUSED")) return null;
  const paused = state === "PAUSED";
  const label = paused ? "Resume the agent" : "Pause the agent";
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={busy}
      onClick={() => void send(`/operations/${session.operation_id}/${paused ? "activate" : "pause"}`, paused ? undefined : { reason: "Paused in the control room" })}
      className={`-ml-1 flex h-9 items-center gap-1.5 rounded-control px-2 text-sm transition-colors ${paused ? "bg-tape font-medium text-ink" : "text-sign-soft hover:bg-sign-raised hover:text-white"}`}
    >
      {paused ? <Play size={14} fill="currentColor" aria-hidden /> : <Pause size={14} fill="currentColor" aria-hidden />}
      {paused ? "Resume" : "Pause"}
    </button>
  );
}

/** The venue selector: each evening is its own demo. */
function Evenings({ label }: { label: string }) {
  const { scenarios, venue } = useRoom();
  const { open, busy, error } = useEvening();
  return (
    <Menu
      label={`Venue: ${label}`}
      button={
        <span className="flex min-w-0 items-center gap-2">
          <span className="truncate">{label}</span>
          <ChevronDown {...ICON} className="shrink-0" />
        </span>
      }
      left
    >
      <p className="px-3 pt-2 pb-1 text-sm text-soft">Opens as a new demo</p>
      {scenarios.map((s) => (
        <button
          key={s.key}
          type="button"
          disabled={busy || s.key === venue}
          onClick={() => void open(s.key)}
          className="flex w-full items-center gap-3 rounded-control px-3 py-2 text-left transition-colors enabled:hover:bg-wash"
        >
          <img src={`/venues/${s.key}/poster.webp`} alt="" className="h-10 w-16 rounded-tag object-cover" />
          <span className="min-w-0 flex-1">
            <span className="block font-medium">{s.place}</span>
            <span className="block text-sm text-soft">{s.title}</span>
          </span>
          {s.key === venue && <Check {...ICON} />}
        </button>
      ))}
      <Problem error={error} />
    </Menu>
  );
}

function SettingsMenu() {
  const { snap, session } = useOperation();
  const { settings } = useRoom();
  const { send, busy, error } = useWrite();
  const { operation: op, system } = snap;
  const base = `/operations/${session.operation_id}`;
  return (
    <div className="w-72 p-2">
      <label className="flex items-center justify-between gap-4 py-2">
        <span>
          <span className="block font-medium">Live 3D venue</span>
          <span className="block text-sm text-soft">Turn it off on a slow computer</span>
        </span>
        <input type="checkbox" className="size-5 accent-ink" checked={!settings.picture} onChange={(e) => settings.setPicture(!e.target.checked)} />
      </label>
      {op.state === "ACTIVE" && (
        <div className="border-t border-line py-3">
          <MenuButton busy={busy} onClick={() => void send(`${base}/plan`)}>Plan again now</MenuButton>
        </div>
      )}
      <p className="border-t border-line pt-3 text-sm text-soft">
        {snap.viewer.name}. {system.llm_mode === "live" ? `Messages are read by ${modelName(system.llm_model)}` : "Messages are read by fixed rules, no model"}
      </p>
      <Link href="/privacy" className="mt-1 inline-flex min-h-9 items-center font-medium underline decoration-edge underline-offset-4">
        What this demo stores
      </Link>
      <Problem error={error} />
    </div>
  );
}

function MenuButton({ busy, onClick, children }: { busy: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" disabled={busy} onClick={onClick} className="min-h-9 rounded-control border border-ink/20 px-2 text-sm font-medium hover:bg-wash">
      {children}
    </button>
  );
}

function Menu({ label, button, left, children }: { label: string; button: ReactNode; left?: boolean; children: ReactNode }) {
  const { open, setOpen, box } = useOpen();
  return (
    <div ref={box} className={`relative ${left ? "min-w-0" : ""}`}>
      <button
        type="button"
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex h-9 max-w-full min-w-9 items-center justify-center rounded-control px-1 transition-colors hover:bg-sign-raised"
      >
        {button}
      </button>
      {open && (
        <div className={`enter absolute top-11 z-40 rounded-card border border-line bg-card p-2 text-ink shadow-[0_8px_32px_rgb(25_27_28/0.18)] ${left ? "left-0 w-72" : "right-0"}`}>
          {children}
        </div>
      )}
    </div>
  );
}

