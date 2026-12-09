"use client";

// Admin pages are for admins only: anyone else is sent home (the API refuses them too).

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useSession } from "@/lib/session";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { user } = useSession();
  const allowed = user.role === "admin";
  useEffect(() => {
    if (!allowed) router.replace("/");
  }, [allowed, router]);
  return allowed ? <>{children}</> : null;
}
