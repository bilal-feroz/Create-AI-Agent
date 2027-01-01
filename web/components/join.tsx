"use client";

import { Smartphone } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { encode } from "uqr";
import { enterLink, type Persona } from "@/lib/api";
import { useOperation } from "@/lib/use-operation";
import { Button, Field, ICON, inputStyle, linkStyle } from "./ui";

/** Shows a code to scan, so someone else can play one of the people on their own phone. */
export function JoinByPhone({ people }: { people: Persona[] }) {
  const { snap } = useOperation();
  const box = useRef<HTMLDialogElement>(null);
  const [handle, setHandle] = useState("recipient-a");
  const [address, setAddress] = useState("");
  useEffect(() => setAddress(location.origin), []);
  const players = people.filter((p) => ["supplier", "recipient", "carrier"].includes(p.role));
  const who = players.find((p) => p.handle === handle) ?? players[0];
  if (!who) return null;
  const link = `${address}${enterLink(snap.operation.id, who.handle)}&joined=1`;
  return (
    <>
      <Button className="w-full" onClick={() => box.current?.showModal()}>
        <Smartphone {...ICON} />
        Let someone join by phone
      </Button>
      <dialog
        ref={box}
        aria-label="Join by phone"
        className="m-auto w-[min(440px,calc(100vw-32px))] rounded-card border border-line bg-card p-6 backdrop:bg-ink/60"
        onClick={(e) => e.target === box.current && box.current.close()}
      >
        <h2 className="font-sign text-2xl font-medium">Scan to play {who.name}</h2>
        <p className="mt-1 text-soft">Accept the offer, then change your mind. Watch this screen while the agent reacts.</p>
        <Code text={link} label={`Code that opens the page of ${who.name}`} />
        {/^(localhost|127\.)/.test(address.split("//")[1] ?? "") && (
          <p className="mb-4 text-warn">
            A phone cannot reach {address.split("//")[1]}. Open this page under its public address first, or under the address of
            this computer in your network.
          </p>
        )}
        <Field label="Who do they play?">
          <select className={inputStyle} value={who.handle} onChange={(e) => setHandle(e.target.value)}>
            {players.map((p) => (
              <option key={p.handle} value={p.handle}>
                {p.name}, {p.role}
              </option>
            ))}
          </select>
        </Field>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <a href={link} target="_blank" rel="noopener" className={linkStyle}>
            Open it in a new tab instead
          </a>
          <Button onClick={() => box.current?.close()}>Close</Button>
        </div>
      </dialog>
    </>
  );
}

function Code({ text, label }: { text: string; label: string }) {
  const { data, size } = encode(text, { ecc: "M", border: 2 });
  const path = data.flatMap((row, y) => row.map((on, x) => (on ? `M${x} ${y}h1v1h-1z` : ""))).join("");
  return (
    <svg role="img" aria-label={label} viewBox={`0 0 ${size} ${size}`} shapeRendering="crispEdges" className="mx-auto my-5 w-full max-w-[320px]">
      <rect width={size} height={size} fill="#fff" />
      <path d={path} fill="var(--color-ink)" />
    </svg>
  );
}
