"use client";

// One build, kept fresh: asks the server every 2 s while a file is being read or examples are being written,
// and stops once nothing is moving. A failed refresh is retried with a growing wait. `set` takes a build the
// page just got back (e.g. from Make examples) and starts polling again if it is busy.

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { BuildOut } from "@/lib/builds-types";
import { isBusy } from "./format";

export const BUILD_POLL_MS = 2000;
const MAX_RETRY_MS = 30_000;

export function useBuild(id: string) {
  const [build, setBuild] = useState<BuildOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const alive = useRef(true);
  const failures = useRef(0);

  const load = useCallback(async () => {
    clearTimeout(timer.current);
    try {
      const b = await api<BuildOut>(`/api/builds/${encodeURIComponent(id)}`);
      if (!alive.current) return;
      failures.current = 0;
      setBuild(b);
      setError(null);
      if (isBusy(b)) timer.current = setTimeout(load, BUILD_POLL_MS);
    } catch (e) {
      if (!alive.current) return;
      if (e instanceof ApiError && e.status === 404) {
        setError("This set of examples could not be found. It may have been deleted.");
        return;
      }
      failures.current++;
      setError(e instanceof ApiError ? e.message : "This page could not be loaded. Please try again.");
      timer.current = setTimeout(load, Math.min(BUILD_POLL_MS * 2 ** failures.current, MAX_RETRY_MS));
    }
  }, [id]);

  useEffect(() => {
    alive.current = true;
    void load();
    return () => { alive.current = false; clearTimeout(timer.current); };
  }, [load]);

  const set = useCallback((b: BuildOut) => {
    clearTimeout(timer.current);
    setBuild(b);
    if (isBusy(b)) timer.current = setTimeout(load, BUILD_POLL_MS);
  }, [load]);

  return { build, error, set, reload: load };
}
