"use client";

// Follows one run: GET /api/runs/{id} and the new events (after the last seq) every 3 s while the run is active.
// Stops as soon as the run is final. `replace` lets the page show a fresh answer (e.g. from Stop) at once.

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { RunDetail, RunEventOut } from "@/lib/runs-types";
import { isFinal } from "./format";

export const POLL_MS = 3000;
const MAX_EVENTS = 500;

export function useRun(id: string) {
  const [run, setRun] = useState<RunDetail | null>(null);
  const [events, setEvents] = useState<RunEventOut[]>([]);
  const [error, setError] = useState<string | null>(null);
  const lastSeq = useRef(-1);
  const final = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  useEffect(() => {
    let alive = true;
    lastSeq.current = -1;
    final.current = false;
    const tick = async () => {
      try {
        const [detail, fresh] = await Promise.all([
          api<RunDetail>(`/api/runs/${id}`),
          api<RunEventOut[]>(`/api/runs/${id}/events?after=${lastSeq.current}&limit=200`).catch(() => [] as RunEventOut[]),
        ]);
        // A final answer that arrived another way (Stop) wins over a poll that was already on its way.
        if (!alive || final.current) return;
        setRun(detail);
        setError(null);
        const newer = fresh.filter((e) => e.seq > lastSeq.current);
        if (newer.length) {
          lastSeq.current = newer[newer.length - 1].seq;
          setEvents((old) => [...old, ...newer].slice(-MAX_EVENTS));
        }
        if (isFinal(detail.status)) final.current = true;
      } catch (e) {
        if (!alive) return;
        setError(e instanceof ApiError ? e.message : "This training could not be loaded.");
      }
      if (alive && !final.current) timer.current = setTimeout(tick, POLL_MS);
    };
    tick();
    return () => { alive = false; clearTimeout(timer.current); };
  }, [id]);

  const replace = useCallback((detail: RunDetail) => {
    if (isFinal(detail.status)) {
      final.current = true;
      clearTimeout(timer.current);
    }
    setRun(detail);
  }, []);

  return { run, events, error, replace };
}
