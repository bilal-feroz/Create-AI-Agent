"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { ApiError, call, newKey, sessions, type Session, type Snapshot } from "./api";

const EVERY = 1500;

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

/** Reads the current state from the server every 1.5 seconds and after each write. */
export function usePolledOperation(session: Session | null) {
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const newest = useRef(0);

  const refresh = useCallback(async () => {
    if (!session) return null;
    const ticket = ++newest.current;
    try {
      const next = await call<Snapshot>(session.token, `/operations/${session.operation_id}/snapshot`);
      if (ticket === newest.current) {
        setSnap(next);
        setError(null);
      }
      return next;
    } catch (e) {
      if (ticket === newest.current) setError(e as ApiError);
      return null;
    }
  }, [session]);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    const loop = async () => {
      if (!document.hidden) await refresh();
      if (!stopped) timer = setTimeout(loop, EVERY);
    };
    void loop();
    const onShow = () => void (document.hidden || refresh());
    document.addEventListener("visibilitychange", onShow);
    return () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onShow);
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
