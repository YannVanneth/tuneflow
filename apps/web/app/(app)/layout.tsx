"use client";

// The signed-in app: sidebar on the left, the missing-settings banner, then the page. Signed-out visitors go to
// /login (or /setup on a brand-new install); an admin with an unfinished setup goes back to the wizard.

import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AppSidebar } from "@/components/app-sidebar";
import { PAGE, Spinner } from "@/components/kit";
import { SettingsBanner } from "@/components/settings-banner";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import { SessionCtx, type Session } from "@/lib/session";
import type { SetupStatus, User } from "@/lib/types";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const me = await api<User>("/api/auth/me");
        if (me.role === "admin") {
          const status = await api<SetupStatus>("/api/setup/status");
          if (!status.completed) return router.replace("/setup");
        }
        setUser(me);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) {
          const status = await api<SetupStatus>("/api/setup/status").catch(() => null);
          return router.replace(status?.needs_admin ? "/setup" : "/login");
        }
        setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
      }
    })();
  }, [router]);

  const signOut = useCallback(async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    router.replace("/login");
  }, [router]);

  const session = useMemo<Session | null>(() => (user ? { user, signOut } : null), [user, signOut]);

  if (!session) {
    return (
      <div className="grid min-h-full place-items-center text-brand-600">
        {error ? <p role="alert" className="text-sm text-red-600">{error}</p> : <Spinner />}
      </div>
    );
  }

  return (
    <SessionCtx.Provider value={session}>
      <div className="flex min-h-full flex-col md:flex-row">
        <AppSidebar />
        <main className="scroll-thin min-w-0 flex-1">
          <SettingsBanner key={path === "/admin/settings" ? "settings" : "other"} role={session.user.role}
            className={cn(PAGE.list, "pb-0 lg:pb-0")} />
          {children}
        </main>
      </div>
    </SessionCtx.Provider>
  );
}
