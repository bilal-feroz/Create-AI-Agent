import { clock } from "@/lib/format";
import { TripChart, TripKey, type Trip } from "./trip-chart";

const at = (time: string) => `2027-01-20T${time}:00+04:00`;
const EVENING = { start: at("18:15"), now: at("18:35"), exit: at("21:45"), clearance: at("22:00") };

function trip(offer: string, lot: string, need: string, state: string, load: [string, string], unload: [string, string]): Trip {
  return {
    id: offer, offer, lot, need, state,
    ended: state === "Cancelled",
    load: [at(load[0]), at(load[1])],
    unload: [at(unload[0]), at(unload[1])],
    confirmed: [],
    summary: "",
  };
}

/** What the demo shows after Recipient A has cancelled and Recipient B has accepted. Same chart as the control room. */
const TRIPS = [
  trip("O-1", "P", "A", "Cancelled", ["19:00", "19:20"], ["19:40", "19:50"]),
  trip("O-2", "S", "C", "Booked", ["19:25", "19:40"], ["19:55", "20:05"]),
  trip("O-3", "T", "D", "Booked", ["19:45", "20:00"], ["20:15", "20:25"]),
  trip("O-4", "P", "B", "Booked", ["19:00", "19:20"], ["19:55", "20:05"]),
];

export function EveningPreview() {
  return (
    <figure
      role="img"
      aria-label="The control room at 18:35 in the demo. Recipient A cancelled the plywood panels, lot P, and the agent booked them for Recipient B on another trip before the last safe exit."
      className="overflow-hidden rounded-[16px] bg-card shadow-[0_8px_40px_rgb(23_24_26/0.18)]"
    >
      <figcaption className="flex flex-wrap items-center justify-between gap-x-8 gap-y-1 bg-sign px-5 py-4 text-white">
        <span>
          Recipient A cancelled lot P
          <span className="block text-sm text-sign-soft">The agent booked it for Recipient B instead</span>
        </span>
        <span className="num flex items-baseline gap-3">
          <span className="font-sign text-2xl font-medium">18:35</span>
          <span className="text-sm text-tape">3 h 25 min to clearance</span>
        </span>
      </figcaption>
      <TripChart trips={TRIPS} evening={EVENING} time={clock} />
      <div className="border-t border-line px-5 py-3 max-sm:hidden">
        <TripKey evening={EVENING} time={clock} />
      </div>
    </figure>
  );
}
