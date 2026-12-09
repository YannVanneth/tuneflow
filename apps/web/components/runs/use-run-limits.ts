"use client";

// GET /api/runs/limits once: the team's per-run limit, the budget left, and whether GPU demo mode is on.
// null until it answers (or if it fails: the pages then fall back to their defaults and show no demo note).

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { RunLimits } from "@/lib/runs-types";

export function useRunLimits(): RunLimits | null {
  const [limits, setLimits] = useState<RunLimits | null>(null);
  useEffect(() => {
    let alive = true;
    api<RunLimits>("/api/runs/limits").then((l) => { if (alive) setLimits(l); }).catch(() => {});
    return () => { alive = false; };
  }, []);
  return limits;
}
