"use client";

import { Camera } from "lucide-react";
import { useState } from "react";
import { modelName } from "@/lib/format";
import { shrink, type Photo } from "@/lib/photo";
import { useOperation, useWrite } from "@/lib/use-operation";
import example from "./example-leftovers.jpg";
import { Button, Card, Field, ICON, inputStyle, linkStyle, Problem } from "./ui";

/** Fits the panels in the picture, and what Recipients A and B of the demo are waiting for. */
const EXAMPLE_NOTE =
  "Panels are plywood, 1200 x 600 x 18 mm, 12 kg each, 400 litres and 1.2 m long when packed. AED 80 for all 8, ready at 18:45, collect before 21:45";

/** One photo of leftovers becomes one draft for each kind of item. Only where a model can look at it. */
export function NewPhoto() {
  const { session, snap } = useOperation();
  const { send, busy, error } = useWrite();
  const [open, setOpen] = useState(false);
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [note, setNote] = useState("");
  const [unreadable, setUnreadable] = useState(false);
  if (snap.system.llm_mode !== "live") return null;
  const model = modelName(snap.system.llm_model);

  async function choose(file: Blob | undefined) {
    setUnreadable(false);
    if (!file) return;
    try {
      setPhoto(await shrink(file));
    } catch {
      setPhoto(null);
      setUnreadable(true);
    }
  }
  function close() {
    setOpen(false);
    setPhoto(null);
    setNote("");
    setUnreadable(false);
  }

  if (!open) {
    return (
      <Button look="primary" onClick={() => setOpen(true)}>
        <Camera {...ICON} />
        Take a photo
      </Button>
    );
  }
  return (
    <Card className="mb-4 w-full">
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          if (!photo) return;
          const { media_type, data } = photo;
          if (await send(`/operations/${session.operation_id}/photos`, { media_type, data, note })) close();
        }}
      >
        <Field
          label="Photo of what is left"
          hint={`${model} at Anthropic looks at it and lists the items. We do not keep the photo. Leave people out of it.`}
        >
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className={`${inputStyle} file:mr-3 file:border-0 file:bg-transparent file:font-medium`}
            disabled={busy}
            onChange={(e) => void choose(e.target.files?.[0])}
          />
        </Field>
        {snap.system.app_mode === "demo" && !photo && (
          <button
            type="button"
            className={`${linkStyle} min-h-11 md:min-h-8`}
            onClick={async () => {
              setNote(EXAMPLE_NOTE);
              void choose(await (await fetch(example.src)).blob());
            }}
          >
            Use an example, a computer-made picture
          </button>
        )}
        {unreadable && <p role="alert" className="text-bad">This file cannot be opened as a picture. Use a JPEG, PNG or WebP photo.</p>}
        {photo && (
          // A picture the visitor just chose, already in memory.
          // eslint-disable-next-line @next/next/no-img-element
          <img src={photo.preview} alt="The photo you chose" className={`max-h-80 rounded-control ${busy ? "opacity-60" : ""}`} />
        )}
        <Field label="What a photo cannot show" hint="Optional. Weight, size, price and times, in English or Arabic.">
          <textarea
            dir="auto"
            rows={3}
            className={inputStyle}
            maxLength={1000}
            disabled={busy}
            placeholder="Panels 12 kg each, all ready at 18:45"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </Field>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" look="primary" disabled={!photo || busy}>
            {busy ? "Looking…" : "List the items"}
          </Button>
          <Button disabled={busy} onClick={close}>
            Close
          </Button>
          {busy && <p role="status" className="text-soft">{model} is looking at your photo. This can take up to half a minute.</p>}
        </div>
        <Problem error={error} />
      </form>
    </Card>
  );
}
