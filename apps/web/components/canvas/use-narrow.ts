"use client";
import { useSyncExternalStore } from "react";

const NARROW = "(max-width: 767px)";

/** True on screens under 768 px wide (never during server rendering, or where matchMedia is missing). */
export function useNarrow(): boolean {
  return useSyncExternalStore(
    (cb) => {
      if (typeof window === "undefined" || !window.matchMedia) return () => {};
      const m = window.matchMedia(NARROW);
      m.addEventListener?.("change", cb);
      return () => m.removeEventListener?.("change", cb);
    },
    () => (typeof window !== "undefined" && !!window.matchMedia && window.matchMedia(NARROW).matches),
    () => false,
  );
}
