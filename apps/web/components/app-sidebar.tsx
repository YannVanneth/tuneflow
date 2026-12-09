"use client";

// The left sidebar: logo, navigation (Admin only for admins), language switch and the signed-in person with Sign out.
// 264px wide, folds to a 68px rail with Ctrl+B. On small screens a top bar opens the same menu as a drawer.

import { IconBell, IconDatabase, IconFolders, IconLayoutSidebarLeftCollapse, IconLayoutSidebarLeftExpand, IconLogout, IconMenu2, IconPlayerPlay, IconSettings, IconUsers, IconX } from "@tabler/icons-react";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { IconButton } from "@/components/kit";
import { LangToggle } from "@/components/lang-toggle";
import { Logo } from "@/components/logo";
import { DesktopSidebar, Sidebar } from "@/components/ui/sidebar";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import { useSession } from "@/lib/session";

type NavItem = { href: string; label: string; icon: React.ReactNode; also?: string };

const MAIN: NavItem[] = [
  // Home is about starting a project too, so Projects stays lit there.
  { href: "/projects", label: "Projects", icon: <IconFolders />, also: "/" },
  { href: "/data", label: "Your data", icon: <IconDatabase /> },
  { href: "/runs", label: "Trainings", icon: <IconPlayerPlay /> },
];
const ADMIN: NavItem[] = [
  { href: "/admin/settings", label: "Settings", icon: <IconSettings /> },
  { href: "/admin/team", label: "Team", icon: <IconUsers /> },
];
const ACCOUNT: NavItem[] = [
  { href: "/account/notifications", label: "Notifications", icon: <IconBell /> },
];

function NavLink({ item, open, onClick }: { item: NavItem; open: boolean; onClick?: () => void }) {
  const { t } = useI18n();
  const path = usePathname();
  const active = path.startsWith(item.href) || (item.also != null && path === item.also);
  return (
    <Link href={item.href} onClick={onClick} aria-current={active ? "page" : undefined} title={open ? undefined : t(item.label)}
      className={cn("flex items-center gap-2.5 rounded-xl px-2 py-2 text-sm text-neutral-700 transition-colors hover:bg-neutral-200/60 [&_svg]:size-[18px] [&_svg]:shrink-0",
        active && "bg-white font-semibold text-neutral-900 shadow-sm ring-1 ring-neutral-200 hover:bg-white [&_svg]:text-brand-600")}>
      {item.icon}
      <span className={cn("truncate", !open && "sr-only")}>{t(item.label)}</span>
    </Link>
  );
}

function SidebarContent({ open, onNavigate }: { open: boolean; onNavigate?: () => void }) {
  const { t } = useI18n();
  const { user, signOut } = useSession();
  return (
    <>
      <nav aria-label={t("Main")} className="flex flex-col gap-0.5">
        {MAIN.map((i) => <NavLink key={i.href} item={i} open={open} onClick={onNavigate} />)}
        {user.role === "admin" && (
          <>
            <p className={cn("px-2 pt-4 pb-1 text-[11px] font-bold tracking-widest text-neutral-500 uppercase", !open && "sr-only")}>{t("Admin")}</p>
            {!open && <div className="my-2 border-t border-neutral-200" />}
            {ADMIN.map((i) => <NavLink key={i.href} item={i} open={open} onClick={onNavigate} />)}
          </>
        )}
      </nav>
      <div className="mt-auto flex flex-col gap-3">
        <div className="flex flex-col gap-0.5">
          {ACCOUNT.map((i) => <NavLink key={i.href} item={i} open={open} onClick={onNavigate} />)}
        </div>
        {open && <LangToggle className="self-start" />}
        <div className={cn("flex items-center gap-2 rounded-xl border border-neutral-200 bg-white p-2 shadow-sm", !open && "flex-col border-0 bg-transparent p-0 shadow-none")}>
          <span className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-500/15 text-xs font-bold text-brand-700" aria-hidden>
            {(user.name || user.email).slice(0, 1).toUpperCase()}
          </span>
          {open && (
            <span className="flex min-w-0 flex-1 flex-col leading-tight">
              <span className="truncate text-sm font-semibold">{user.name || user.email}</span>
              <span className="truncate text-[11px] text-neutral-500">{t(user.role === "admin" ? "Admin" : "Member")}</span>
            </span>
          )}
          <IconButton label={t("Sign out")} onClick={() => void signOut()}><IconLogout /></IconButton>
        </div>
      </div>
    </>
  );
}

export function AppSidebar() {
  const { t } = useI18n();
  const [open, setOpen] = useState(true);
  const [drawer, setDrawer] = useState(false);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") { e.preventDefault(); setOpen((o) => !o); }
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, []);

  return (
    <>
      <Sidebar open={open} setOpen={setOpen}>
        <DesktopSidebar className="sticky top-0 h-screen gap-6 px-3">
          <div className={cn("flex items-center justify-between gap-2", !open && "flex-col")}>
            <Link href="/" aria-label={t("Home")} className="min-w-0 px-1"><Logo withName={open} /></Link>
            <IconButton label={open ? t("Collapse sidebar") : t("Expand sidebar")} onClick={() => setOpen(!open)}>
              {open ? <IconLayoutSidebarLeftCollapse /> : <IconLayoutSidebarLeftExpand />}
            </IconButton>
          </div>
          <SidebarContent open={open} />
        </DesktopSidebar>
      </Sidebar>

      <div className="flex h-14 items-center justify-between border-b border-neutral-200 bg-neutral-100/80 px-4 md:hidden">
        <Link href="/" aria-label={t("Home")}><Logo size={28} /></Link>
        <IconButton label={t("Open menu")} onClick={() => setDrawer(true)}><IconMenu2 /></IconButton>
      </div>
      <AnimatePresence>
        {drawer && (
          <motion.div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm md:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            onClick={(e) => e.target === e.currentTarget && setDrawer(false)}>
            <motion.div initial={{ x: "-100%" }} animate={{ x: 0 }} exit={{ x: "-100%" }} transition={{ duration: 0.25, ease: "easeOut" }}
              className="flex h-full w-[264px] flex-col gap-6 bg-neutral-100 px-3 py-4 shadow-xl">
              <div className="flex items-center justify-between">
                <Logo />
                <IconButton label={t("Close")} onClick={() => setDrawer(false)}><IconX /></IconButton>
              </div>
              <SidebarContent open onNavigate={() => setDrawer(false)} />
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
