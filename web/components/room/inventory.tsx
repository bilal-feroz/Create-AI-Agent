"use client";

import { FileSearch } from "lucide-react";
import { clock, kg, pieces } from "@/lib/format";
import { DRAWN, inOrder, lotPicture, useRoom } from "@/lib/room";
import { LIVE } from "@/lib/twin";
import { useOperation } from "@/lib/use-operation";
import { Button, ICON } from "../ui";
import { LotChip } from "./chip";

/** Everything on the floor. Choosing a row shows the lot in the venue beside it. */
export function Inventory() {
  const { snap } = useOperation();
  const { venue, focus, pick, openLot } = useRoom();
  const zone = snap.operation.timezone;
  return (
    <section aria-label="Materials" className="min-h-0 min-w-0 overflow-auto rounded-card border border-line bg-card" tabIndex={0}>
      <table className="w-full text-left">
        <thead className="sticky top-0 z-10 bg-card text-sm text-soft shadow-[0_1px_0_var(--color-line)]">
          <tr>
            <th className="py-2.5 pl-4 font-medium">Material</th>
            <th className="px-3 text-right font-medium">Weight</th>
            <th className="px-3 font-medium max-md:hidden">Goes to</th>
            <th className="px-3 font-medium">Status</th>
            <th className="px-3 font-medium max-md:hidden">Collect by</th>
            <th className="pr-4 max-sm:hidden">
              <span className="sr-only">Evidence</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {inOrder(snap.lots, venue).map((lot) => {
            const offer = snap.offers.findLast((o) => o.lot_id === lot.id && LIVE.includes(o.state));
            const picked = snap.shipments.find((s) => s.offer_id === offer?.id)?.picked_up_at;
            const by = offer?.pickup_end ?? lot.available_until;
            return (
              <tr key={lot.id} onClick={() => pick(lot.id)} className={`cursor-pointer transition-colors ${focus?.id === lot.id ? "bg-tape/18" : "hover:bg-wash"}`}>
                <th scope="row" className="py-2 pl-4 font-normal">
                  <button type="button" aria-pressed={focus?.id === lot.id} className="flex items-center gap-3 text-left">
                    <img src={lotPicture(venue, lot.code, DRAWN[venue])} alt="" className="h-14 w-[75px] shrink-0 object-contain max-sm:hidden" />
                    <span>
                      <span className="block font-semibold">{lot.title}</span>
                      <span className="num block text-sm text-soft">
                        Lot {lot.code}
                        {lot.quantity !== null && `, ${pieces(lot.quantity)}`}
                      </span>
                    </span>
                  </button>
                </th>
                <td className="num px-3 text-right font-medium whitespace-nowrap">{lot.mass_g === null ? "Not given" : kg(lot.mass_g)}</td>
                <td className="px-3 whitespace-nowrap max-md:hidden">{offer?.destination ?? <span className="text-muted">Nobody yet</span>}</td>
                <td className="px-3">
                  <LotChip state={lot.state} />
                </td>
                <td className="num px-3 whitespace-nowrap max-md:hidden">{picked ? `Left ${clock(picked, zone)}` : by ? clock(by, zone) : "Not given"}</td>
                <td className="pr-4 text-right max-sm:hidden">
                  <Button
                    onClick={(e) => {
                      e.stopPropagation();
                      openLot(lot.id);
                    }}
                    aria-label={`Evidence for lot ${lot.code}`}
                  >
                    <FileSearch {...ICON} />
                    Evidence
                  </Button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
