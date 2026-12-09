"use client";

// The signed-in person, for pages inside the app shell (app/(app)/layout.tsx loads it).

import { createContext, useContext } from "react";
import type { User } from "@/lib/types";

export type Session = { user: User; signOut: () => Promise<void> };

export const SessionCtx = createContext<Session | null>(null);

export function useSession(): Session {
  const s = useContext(SessionCtx);
  if (!s) throw new Error("useSession must be used inside the app shell");
  return s;
}
