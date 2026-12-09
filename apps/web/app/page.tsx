"use client";

// Interim home: sends visitors to setup or sign-in, else greets the signed-in person. The app shell replaces it.

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Spinner } from "@/components/kit";
import { Logo } from "@/components/logo";
import { api } from "@/lib/api";
import type { SetupStatus, User } from "@/lib/types";

export default function Home() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  useEffect(() => {
    api<User>("/api/auth/me").then(setUser).catch(async () => {
      const s = await api<SetupStatus>("/api/setup/status").catch(() => null);
      router.replace(s?.needs_admin ? "/setup" : "/login");
    });
  }, [router]);
  return (
    <main className="grid min-h-full place-items-center">
      {user ? <div className="flex flex-col items-center gap-3"><Logo /><p className="text-sm">{user.name}</p></div> : <Spinner />}
    </main>
  );
}
