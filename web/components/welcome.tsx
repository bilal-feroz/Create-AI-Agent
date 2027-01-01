"use client";

import { X } from "lucide-react";
import { useState } from "react";
import { useOperation } from "@/lib/use-operation";
import { ICON } from "./ui";

const PART: Record<string, string> = {
  supplier: "You built a stand and want the leftovers gone before the hall closes. Accept an offer, or write that you need another price.",
  recipient: "You want to buy used stand material tonight. Accept an offer, then write that you cannot take it after all.",
  carrier: "You drive the van. Accept a trip, then write that you are stuck in traffic.",
};

/** For someone who scanned the code and has never seen this page. */
export function Welcome() {
  const { session, snap } = useOperation();
  const [open, setOpen] = useState(true);
  if (!session.joined || !open) return null;
  return (
    <section aria-label="Your part" className="enter mb-8 flex items-start gap-3 rounded-card bg-sign p-5 text-white">
      <div className="flex-1">
        <h2 className="font-sign text-2xl font-medium">You are now {snap.viewer.name}</h2>
        <p className="mt-1">{PART[snap.viewer.role]}</p>
        <p className="mt-2 text-sm text-sign-soft">A made-up person in a made-up scenario. What you do shows on the big screen at once.</p>
      </div>
      <button type="button" aria-label="Close this" className="on-sign -m-2 p-3" onClick={() => setOpen(false)}>
        <X {...ICON} />
      </button>
    </section>
  );
}
