"use client";

import { IconArrowRight } from "@tabler/icons-react";
import { useState } from "react";
import { Button, Field, Input } from "@/components/kit";
import { api, ApiError } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { User } from "@/lib/types";

/** The very first account. It becomes the admin and is signed in straight away. */
export function AdminStep({ onCreated }: { onCreated: (u: User) => void }) {
  const { t } = useI18n();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tried, setTried] = useState(false);

  const emailBad = tried && !/^\S+@\S+$/.test(email.trim());
  const pwBad = tried && password.length < 8;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (!/^\S+@\S+$/.test(email.trim()) || password.length < 8) return;
    setBusy(true);
    setError(null);
    try {
      const user = await api<User>("/api/setup/admin", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), email: email.trim(), password }),
      });
      onCreated(user);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t("Creating the account did not work. Please try again."));
      setBusy(false);
    }
  };

  return (
    <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
      <Field label="Your name" km="ឈ្មោះរបស់អ្នក">
        <Input value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" placeholder="Sokha" />
      </Field>
      <Field label="Email" km="អ៊ីមែល" error={emailBad ? t("Enter a valid email address, for example name@example.com.") : undefined}>
        <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder="name@example.com" />
      </Field>
      <Field label="Password" km="ពាក្យសម្ងាត់" hint={t("At least 8 characters.")}
        error={pwBad ? t("Use at least 8 characters.") : undefined}>
        <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
      </Field>
      {error && <p role="alert" className="text-[13px] font-medium text-red-600">{error}</p>}
      <div className="flex justify-end border-t border-neutral-200 pt-4">
        <Button type="submit" variant="primary" loading={busy}>{t("Create account")}<IconArrowRight /></Button>
      </div>
    </form>
  );
}
