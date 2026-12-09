"use client";

// Admin → Team: who can sign in, their role and how much each may spend per month. A search box narrows a long
// team; long names and emails are cut short with the full text as a tooltip.

import { IconPencil, IconPlus, IconTrash, IconUsers } from "@tabler/icons-react";
import { useCallback, useEffect, useState } from "react";
import { Badge, Button, Card, EmptyState, Field, IconButton, Input, Modal, PAGE, PageHeader, SearchBox, Select, Spinner, useToast } from "@/components/kit";
import { BudgetLine } from "@/components/runs/budget-line";
import { api, ApiError } from "@/lib/api";
import { parseDollars } from "@/lib/money";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";
import type { Role, User } from "@/lib/types";

const errorText = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);

function RoleSelect({ value, onChange }: { value: Role; onChange: (r: Role) => void }) {
  const { t } = useI18n();
  return (
    <Field label="Role" km="តួនាទី" hint={t("Admins can change settings and manage the team.")}>
      <Select aria-label="Role" value={value} onChange={(e) => onChange(e.target.value as Role)}>
        <option value="member">{t("Member")}</option>
        <option value="admin">{t("Admin")}</option>
      </Select>
    </Field>
  );
}

function AddMember({ open, onClose, onAdded }: { open: boolean; onClose: () => void; onAdded: () => void }) {
  const { t } = useI18n();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("member");
  const [budget, setBudget] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) { setName(""); setEmail(""); setPassword(""); setRole("member"); setBudget(""); setError(null); }
  }, [open]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password.length < 8) return setError(t("The password needs at least 8 characters."));
    const parsed = parseDollars(budget);
    if (!parsed.ok) return setError(t("Enter a budget of 0 or more."));
    setBusy(true);
    setError(null);
    try {
      await api("/api/users", {
        method: "POST",
        body: JSON.stringify({ name: name.trim(), email: email.trim(), password, role, monthly_budget_usd: parsed.value }),
      });
      onAdded();
      onClose();
    } catch (err) {
      setError(errorText(err, t("Adding this person did not work. Please try again.")));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title={t("Add a team member")}>
      <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
        <Field label="Name" km="ឈ្មោះ"><Input value={name} onChange={(e) => setName(e.target.value)} autoFocus /></Field>
        <Field label="Email" km="អ៊ីមែល"><Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@example.com" /></Field>
        <Field label="Password" km="ពាក្យសម្ងាត់" hint={t("Share it with them privately. At least 8 characters.")}>
          <Input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <RoleSelect value={role} onChange={setRole} />
        <Field label="Monthly budget (US$)" km="ថវិកាប្រចាំខែ (ដុល្លារ)" hint={t("Leave blank to use the team default.")}>
          <Input type="number" min={0} inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value)} />
        </Field>
        {error && <p role="alert" className="text-[13px] font-medium text-red-600">{error}</p>}
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="ghost" onClick={onClose}>{t("Cancel")}</Button>
          <Button type="submit" variant="primary" loading={busy}>{t("Add member")}</Button>
        </div>
      </form>
    </Modal>
  );
}

function EditMember({ user, onClose, onSaved }: { user: User | null; onClose: () => void; onSaved: () => void }) {
  const { t } = useI18n();
  const [role, setRole] = useState<Role>("member");
  const [budget, setBudget] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (user) { setRole(user.role); setBudget(String(user.monthly_budget_usd)); setError(null); }
  }, [user]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    const parsed = parseDollars(budget);
    if (!parsed.ok || parsed.value === null) return setError(t("Enter a budget of 0 or more."));
    setBusy(true);
    setError(null);
    try {
      await api(`/api/users/${user.id}`, { method: "PATCH", body: JSON.stringify({ role, monthly_budget_usd: parsed.value }) });
      onSaved();
      onClose();
    } catch (err) {
      setError(errorText(err, t("Saving did not work. Please try again.")));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={!!user} onClose={onClose} title={t("Edit {name}", { name: user?.name || user?.email || "" })}>
      <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
        <RoleSelect value={role} onChange={setRole} />
        <Field label="Monthly budget (US$)" km="ថវិកាប្រចាំខែ (ដុល្លារ)">
          <Input type="number" min={0} inputMode="decimal" value={budget} onChange={(e) => setBudget(e.target.value)} />
        </Field>
        {error && <p role="alert" className="text-[13px] font-medium text-red-600">{error}</p>}
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="ghost" onClick={onClose}>{t("Cancel")}</Button>
          <Button type="submit" variant="primary" loading={busy}>{t("Save")}</Button>
        </div>
      </form>
    </Modal>
  );
}

function RemoveMember({ user, onClose, onRemoved }: { user: User | null; onClose: () => void; onRemoved: () => void }) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => setError(null), [user]);
  const remove = async () => {
    if (!user) return;
    setBusy(true);
    try {
      await api(`/api/users/${user.id}`, { method: "DELETE" });
      onRemoved();
      onClose();
    } catch (err) {
      setError(errorText(err, t("Removing this person did not work. Please try again.")));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Modal open={!!user} onClose={onClose} title={t("Remove {name}?", { name: user?.name || user?.email || "" })}>
      <p className="text-sm text-neutral-600">{t("They will no longer be able to sign in. Their finished work stays with the team.")}</p>
      {error && <p role="alert" className="mt-3 text-[13px] font-medium text-red-600">{error}</p>}
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>{t("Cancel")}</Button>
        <Button variant="danger" loading={busy} onClick={remove}><IconTrash />{t("Remove")}</Button>
      </div>
    </Modal>
  );
}

export default function TeamPage() {
  const { t, num } = useI18n();
  const { toast } = useToast();
  const { user: me } = useSession();
  const [users, setUsers] = useState<User[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<User | null>(null);
  const [removing, setRemoving] = useState<User | null>(null);
  const [query, setQuery] = useState("");

  const load = useCallback(() => {
    api<User[]>("/api/users").then(setUsers).catch((e) => setError(errorText(e, t("The team list could not be loaded."))));
  }, [t]);
  useEffect(load, [load]);

  const money = (n: number) => `$${num(n.toFixed(2))}`;
  const q = query.trim().toLowerCase();
  const shown = users?.filter((u) => !q || u.name.toLowerCase().includes(q) || u.email.toLowerCase().includes(q)) ?? [];

  return (
    <div className={PAGE.list}>
      <PageHeader title={t("Team")} description={t("Everyone who can sign in, and how much each person may spend per month.")}
        actions={<Button variant="primary" onClick={() => setAdding(true)}><IconPlus />{t("Add member")}</Button>} />
      <BudgetLine className="-mt-2" />
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      {users && users.length > 0 && <SearchBox label={t("Search the team")} value={query} onChange={setQuery} />}
      <Card className="p-0">
        {!users && !error && <div className="grid place-items-center py-14 text-brand-600"><Spinner /></div>}
        {users && users.length === 0 && (
          <EmptyState compact icon={<IconUsers />} title={t("No one here yet")}>{t("Add your first team member.")}</EmptyState>
        )}
        {users && users.length > 0 && shown.length === 0 && (
          <p className="px-4 py-10 text-center text-sm text-neutral-500">{t("No one matches your search.")}</p>
        )}
        {shown.length > 0 && (
          <div className="scrollbar-visible relative overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-neutral-200 text-[11px] font-bold tracking-widest text-neutral-500 uppercase">
                  <th className="px-4 py-3 font-bold">{t("Name")}</th>
                  <th className="px-4 py-3 font-bold">{t("Email")}</th>
                  <th className="hidden px-4 py-3 font-bold sm:table-cell">{t("Role")}</th>
                  <th className="px-4 py-3 text-right font-bold">{t("Monthly budget")}</th>
                  <th className="px-4 py-3"><span className="sr-only">{t("Actions")}</span></th>
                </tr>
              </thead>
              <tbody>
                {shown.map((u) => (
                  <tr key={u.id} className="border-b border-neutral-100 last:border-0">
                    <td className="px-4 py-3 font-semibold">
                      <span className="flex items-baseline gap-2">
                        <span className="block max-w-[9rem] truncate sm:max-w-[14rem]" title={u.name || undefined}>{u.name || "—"}</span>
                        {u.id === me.id && <span className="shrink-0 text-xs font-normal text-neutral-500">({t("you")})</span>}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-neutral-600">
                      <span className="block max-w-[10rem] truncate sm:max-w-[18rem]" title={u.email}>{u.email}</span>
                    </td>
                    <td className="hidden px-4 py-3 sm:table-cell"><Badge tone={u.role === "admin" ? "brand" : "neutral"}>{t(u.role === "admin" ? "Admin" : "Member")}</Badge></td>
                    <td className="px-4 py-3 text-right tabular-nums">{money(u.monthly_budget_usd)}</td>
                    <td className="px-2 py-2">
                      <div className="flex justify-end gap-0.5">
                        <IconButton label={t("Edit")} onClick={() => setEditing(u)}><IconPencil /></IconButton>
                        {u.id !== me.id && (
                          <IconButton label={t("Remove")} className="hover:bg-red-50 hover:text-red-600" onClick={() => setRemoving(u)}><IconTrash /></IconButton>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <AddMember open={adding} onClose={() => setAdding(false)} onAdded={() => { load(); toast(t("Member added."), "ok"); }} />
      <EditMember user={editing} onClose={() => setEditing(null)} onSaved={() => { load(); toast(t("Saved."), "ok"); }} />
      <RemoveMember user={removing} onClose={() => setRemoving(null)} onRemoved={() => { load(); toast(t("Removed."), "ok"); }} />
    </div>
  );
}
