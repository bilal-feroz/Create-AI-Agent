"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { ApiError, call, newKey, sessions, type Session, type Snapshot } from "./api";

const EVERY = 1500;
/** A page where nothing happens asks less often after two minutes. After half an hour it waits until someone is there. */
const CALM = { after: 2 * 60_000, every: 4000 };
const REST_AFTER = 30 * 60_000;
const PRESENCE = ["pointerdown", "pointermove", "keydown", "wheel"] as const;

export type Operation = {
  session: Session;
  snap: Snapshot;
  /** Set while the last refresh failed, so the screen can say it is showing old data. */
  stale: ApiError | null;
  /** Loads the newest state, and gives it back when that worked. */
  refresh: () => Promise<Snapshot | null>;
};

export const OperationContext = createContext<Operation | null>(null);

export function useOperation(): Operation {
  const value = useContext(OperationContext);
  if (!value) throw new Error("useOperation is only available inside a Screen");
  return value;
}

/** Asks the server for news every 1.5 seconds and after each write. Without news the answer is empty. */
export function usePolledOperation(session: Session | null) {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const newest = useRef(0);
  const held = useRef<{ session: Session; snap: Snapshot } | null>(null);
  const lively = useRef(0);

  const refresh = useCallback(async () => {
    if (!session) return null;
    const ticket = ++newest.current;
    const mine = () => (held.current?.session === session ? held.current.snap : null);
    try {
      const have = mine()?.tag;
      const path = `/operations/${session.operation_id}/snapshot${have ? `?have=${have}` : ""}`;
      const news = await call<Snapshot | null>(session.token, path);
      if (ticket === newest.current) {
        setError(null);
        if (news) {
          held.current = { session, snap: news };
          lively.current = Date.now();
          setSnap(news);
        }
      }
      return news ?? mine();
    } catch (e) {
      if (ticket === newest.current) setError(e as ApiError);
      return null;
    }
  }, [session]);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    const quiet = () => Date.now() - lively.current;
    const loop = async () => {
      if (quiet() > REST_AFTER) {
        setError(new ApiError(0, "RESTING", "Nobody was here for half an hour. Tap or move the mouse for the newest state."));
      } else if (!document.hidden) {
        await refresh();
      }
      if (!stopped) timer = setTimeout(loop, quiet() > CALM.after ? CALM.every : EVERY);
    };
    const wake = () => {
      const slept = quiet() > CALM.after;
      lively.current = Date.now();
      if (slept) void refresh();
    };
    const onShow = () => {
      if (document.hidden) return;
      lively.current = Date.now();
      void refresh();
    };
    lively.current = Date.now();
    void loop();
    document.addEventListener("visibilitychange", onShow);
    for (const sign of PRESENCE) addEventListener(sign, wake, { passive: true });
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onShow);
      for (const sign of PRESENCE) removeEventListener(sign, wake);
    };
  }, [refresh]);

  return { snap, error, refresh };
}

/** The signed-in person of this tab. Undefined until the browser has been asked. */
export function useSession(): Session | null | undefined {
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  useEffect(() => setSession(sessions.read()), []);
  return session;
}

/** Sends one write, then reloads the real state. Nothing is shown as done before the server says so. */
export function useWrite() {
  const { session, refresh } = useOperation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const attempt = useRef<{ key: string; request: string } | null>(null);

  async function send(path: string, body: unknown = {}): Promise<boolean> {
    // Pressing the button again after a lost answer repeats the same request, not a new one.
    const request = path + JSON.stringify(body);
    if (attempt.current?.request !== request) attempt.current = { key: newKey(), request };
    setBusy(true);
    setError(null);
    try {
      await call(session.token, path, body, attempt.current.key);
      attempt.current = null;
      return true;
    } catch (e) {
      const failure = e as ApiError;
      if (failure.status >= 400 && failure.status < 500) attempt.current = null;
      setError(failure);
      return false;
    } finally {
      await refresh();
      setBusy(false);
    }
  }
  return { send, busy, error };
}
