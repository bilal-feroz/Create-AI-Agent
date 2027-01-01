"use client";

import { useState } from "react";
import { call, homeOf, sessions, signIn, type ApiError } from "@/lib/api";

/** Makes a new private demo of one evening and signs this tab in as its coordinator. */
export function useEvening() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  async function open(scenario: string, play = false) {
    setBusy(true);
    setError(null);
    try {
      const { operation_id } = await call<{ operation_id: string }>(null, "/demo/operations", { scenario });
      sessions.save(await signIn(operation_id, "coordinator"));
      // A full load, so the 3D scene of the evening before is gone from memory.
      location.assign(homeOf("coordinator", operation_id) + (play ? "?play" : ""));
    } catch (e) {
      setError(e as ApiError);
      setBusy(false);
    }
  }
  return { open, busy, error };
}
