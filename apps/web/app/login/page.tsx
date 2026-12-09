"use client";

import { IconArrowRight } from "@tabler/icons-react";
import { motion } from "motion/react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button, Card, Field, Input, KmSub } from "@/components/kit";
import { LangToggle } from "@/components/lang-toggle";
import { LogoMark } from "@/components/logo";
import { api, ApiError } from "@/lib/api";
import { PRODUCT_NAME } from "@/lib/brand";
import { useI18n } from "@/lib/i18n";
import type { SetupStatus, User } from "@/lib/types";

/** Where to go once signed in: an admin finishes an unfinished setup first. */
async function landing(user: User): Promise<string> {
  if (user.role !== "admin") return "/";
  const status = await api<SetupStatus>("/api/setup/status");
  return status.completed ? "/" : "/setup";
}

export default function LoginPage() {
  const router = useRouter();
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Already signed in → into the app. Nobody has an account yet → the setup wizard.
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const me = await api<User>("/api/auth/me");
        if (live) router.replace(await landing(me));
      } catch {
        try {
          const status = await api<SetupStatus>("/api/setup/status");
          if (live && status.needs_admin) router.replace("/setup");
        } catch {}
      }
    })();
    return () => { live = false; };
  }, [router]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError(t("Enter your email and password."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const user = await api<User>("/api/auth/login", { method: "POST", body: JSON.stringify({ email: email.trim(), password }) });
      router.replace(await landing(user));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("Signing in did not work. Please try again."));
      setBusy(false);
    }
  };

  return (
    <main className="relative grid min-h-full place-items-center px-4 py-10">
      <LangToggle className="absolute top-4 right-4" />
      <motion.div initial={{ opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={{ duration: 0.35 }}
        className="flex w-full max-w-sm flex-col gap-5">
        <div className="flex flex-col items-center gap-3 text-center">
          <LogoMark size={44} />
          <div className="flex flex-col gap-1">
            <KmSub as="p" className="text-sm text-brand-600">សូមស្វាគមន៍</KmSub>
            <h1 className="text-xl font-semibold tracking-tight">{t("Sign in to {name}", { name: PRODUCT_NAME })}</h1>
          </div>
        </div>
        <Card>
          <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
            <Field label="Email" km="អ៊ីមែល">
              <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" autoFocus placeholder="name@example.com" />
            </Field>
            <Field label="Password" km="ពាក្យសម្ងាត់">
              <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
            </Field>
            {error && <p role="alert" className="text-[13px] font-medium text-red-600">{error}</p>}
            <Button type="submit" variant="primary" size="lg" loading={busy}>{t("Sign in")}<IconArrowRight /></Button>
          </form>
        </Card>
        <p className="text-center text-xs text-neutral-500">{t("Forgot your password? Ask your admin to set a new one.")}</p>
      </motion.div>
    </main>
  );
}
