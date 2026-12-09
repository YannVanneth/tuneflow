"use client";

// Small shared building blocks in the app's design language.

import { IconAlertCircle, IconCheck, IconSearch, IconX } from "@tabler/icons-react";
import { AnimatePresence, motion } from "motion/react";
import { Children, createContext, forwardRef, isValidElement, useCallback, useContext, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { GlowingEffect } from "@/components/ui/glowing-effect";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md" | "lg";
  loading?: boolean;
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", size = "md", loading, className, children, disabled, ...props }, ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      disabled={disabled || loading}
      className={cn(
        "relative inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-lg font-semibold transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4",
        size === "sm" && "h-8 px-3 text-xs",
        size === "md" && "h-9 px-3.5 text-sm",
        size === "lg" && "h-11 px-5 text-[15px] [&_svg]:size-5",
        variant === "primary" && "bg-brand-600 text-white shadow-sm shadow-brand-900/30 hover:bg-brand-700",
        variant === "secondary" && "border border-neutral-200 bg-white hover:bg-neutral-50",
        variant === "ghost" && "text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900",
        variant === "danger" && "text-red-600 hover:bg-red-50",
        className,
      )}
      {...props}
    >
      <span className={cn("inline-flex items-center gap-2", loading && "invisible")}>{children}</span>
      {loading && <Spinner className="absolute" />}
    </button>
  );
});

export function IconButton({ label, className, active, ...props }: React.ComponentProps<"button"> & { label: string; active?: boolean }) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      className={cn(
        "inline-grid size-8 shrink-0 place-items-center rounded-lg text-neutral-500 transition-colors hover:bg-neutral-100 hover:text-neutral-900 disabled:pointer-events-none disabled:opacity-40 [&_svg]:size-[18px]",
        active && "bg-brand-500/10 text-brand-600",
        className,
      )}
      {...props}
    />
  );
}

export function Spinner({ className }: { className?: string }) {
  return <span className={cn("size-4 animate-spin rounded-full border-2 border-current border-r-transparent", className)} />;
}

/** Khmer text that sits under an English label. Shown only while the app is in Khmer, so English stays English. */
export function KmSub({ as: Tag = "span", className, children }: {
  as?: "span" | "p"; className?: string; children: React.ReactNode;
}) {
  const { lang } = useI18n();
  if (lang !== "km") return null;
  return <Tag lang="km" className={cn("font-khmer", className)}>{children}</Tag>;
}

/** A form field: English label with an optional Khmer sub-label (Khmer mode only), then the control, a hint and a plain-words error. */
export function Field({ label, km, hint, error, children, className }: {
  label: string; km?: string; hint?: React.ReactNode; error?: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  return (
    <label className={cn("flex min-w-0 flex-col gap-1.5", className)}>
      <span className="flex flex-col">
        <span className="text-[13px] font-semibold text-neutral-700">{label}</span>
        {km && <KmSub className="text-[11px] text-neutral-500">{km}</KmSub>}
      </span>
      {children}
      {hint && !error && <span className="text-xs text-neutral-500">{hint}</span>}
      {error && <span role="alert" className="text-xs font-medium text-red-600">{error}</span>}
    </label>
  );
}

export const inputClass =
  "h-10 w-full rounded-lg border border-neutral-200 bg-white px-3 text-sm outline-none transition placeholder:text-neutral-400 focus:border-brand-500 focus:ring-4 focus:ring-brand-500/15 disabled:opacity-60";

export const Input = forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...props }, ref) {
  return <input ref={ref} className={cn(inputClass, className)} {...props} />;
});

/** A search field for a list: a magnifier, a plain label for screen readers, and an × to clear it. */
export function SearchBox({ label, value, onChange, placeholder, className }: {
  label: string; value: string; onChange: (v: string) => void; placeholder?: string; className?: string;
}) {
  const { t } = useI18n();
  return (
    <div className={cn("relative w-full sm:max-w-xs", className)}>
      <IconSearch aria-hidden size={16} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-neutral-400" />
      <input type="search" aria-label={label} value={value} placeholder={placeholder ?? label} onChange={(e) => onChange(e.target.value)}
        className={cn(inputClass, "pr-9 pl-9 [&::-webkit-search-cancel-button]:hidden")} />
      {value && (
        <button type="button" aria-label={t("Clear search")} onClick={() => onChange("")}
          className="absolute top-1/2 right-2 grid size-6 -translate-y-1/2 place-items-center rounded-md text-neutral-400 hover:bg-neutral-100 hover:text-neutral-700">
          <IconX size={14} />
        </button>
      )}
    </div>
  );
}

/** A row of choices where exactly one is on (e.g. a status filter): radio buttons that look like tabs. */
export function Segmented<V extends string>({ label, value, options, onChange, className }: {
  label: string; value: V; options: { value: V; label: string }[]; onChange: (v: V) => void; className?: string;
}) {
  return (
    <div role="radiogroup" aria-label={label}
      className={cn("flex max-w-full flex-wrap gap-1 rounded-xl border border-neutral-200 bg-white p-1 shadow-sm", className)}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} onClick={() => onChange(o.value)}
          className={cn("inline-flex h-7 items-center rounded-lg px-2.5 text-[13px] font-semibold transition-colors",
            value === o.value ? "bg-brand-600 text-white shadow-sm" : "text-neutral-600 hover:bg-neutral-100 hover:text-neutral-900")}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

type Opt = { value: string; label: React.ReactNode; text: string; disabled: boolean };

/** The <option>s among `children` (through fragments, lists and conditionals), as data. */
function optionsOf(children: React.ReactNode): Opt[] {
  const out: Opt[] = [];
  const textOf = (n: React.ReactNode): string =>
    n == null || typeof n === "boolean" ? "" : typeof n === "string" || typeof n === "number" ? String(n)
      : Array.isArray(n) ? n.map(textOf).join("") : isValidElement<{ children?: React.ReactNode }>(n) ? textOf(n.props.children) : "";
  const walk = (n: React.ReactNode) => {
    Children.forEach(n, (c) => {
      if (!isValidElement<{ value?: unknown; children?: React.ReactNode; disabled?: boolean }>(c)) return;
      if (c.type === "option") {
        const text = textOf(c.props.children);
        out.push({ value: String(c.props.value ?? text), label: c.props.children, text, disabled: !!c.props.disabled });
      } else {
        walk(c.props.children);
      }
    });
  };
  walk(children);
  return out;
}

/**
 * A dropdown in the app's style. Same props as a <select> with <option> children, and `onChange` gets an event whose
 * `target.value` is the chosen value: a drop-in for it. (The native list is drawn by the system: grey and unstyled
 * in WebKitGTK on Linux.) Keys: arrows, Home/End, Enter/Space, Escape, and typing a letter jumps to it.
 */
export function Select({ className, children, value, onChange, disabled, id, ...rest }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  const { t } = useI18n();
  const options = optionsOf(children);
  const current = String(value ?? "");
  const selected = options.find((o) => o.value === current);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [pos, setPos] = useState<{ left: number; width: number; top?: number; bottom?: number; maxHeight: number } | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const listId = useId();

  const place = () => {
    const r = button.current?.getBoundingClientRect();
    if (!r) return;
    const below = window.innerHeight - r.bottom - 8, above = r.top - 8;
    const up = below < 220 && above > below;
    setPos({ left: r.left, width: Math.max(r.width, 160), maxHeight: Math.min(320, up ? above : below), ...(up ? { bottom: window.innerHeight - r.top + 4 } : { top: r.bottom + 4 }) });
  };
  const show = () => {
    if (disabled || !options.length) return;
    place();
    setActive(Math.max(0, options.findIndex((o) => o.value === current)));
    setOpen(true);
  };
  const close = (focus = true) => { setOpen(false); if (focus) button.current?.focus(); };
  const choose = (o: Opt | undefined) => {
    if (!o || o.disabled) return;
    close();
    if (o.value !== current) onChange?.({ target: { value: o.value }, currentTarget: { value: o.value } } as unknown as React.ChangeEvent<HTMLSelectElement>);
  };
  const step = (from: number, dir: number) => {
    for (let i = from + dir, n = 0; n < options.length; i += dir, n++) {
      const j = (i + options.length) % options.length;
      if (!options[j].disabled) return j;
    }
    return from;
  };

  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => {
      if (!button.current?.contains(e.target as Node) && !list.current?.contains(e.target as Node)) close(false);
    };
    const move = () => place();
    document.addEventListener("pointerdown", away, true);
    window.addEventListener("resize", move);
    window.addEventListener("scroll", move, true);
    return () => { document.removeEventListener("pointerdown", away, true); window.removeEventListener("resize", move); window.removeEventListener("scroll", move, true); };
  }, [open]);
  useEffect(() => { if (open) list.current?.querySelector(`[data-i="${active}"]`)?.scrollIntoView({ block: "nearest" }); }, [open, active]);

  const onKey = (e: React.KeyboardEvent) => {
    if (!open) {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); show(); }
      return;
    }
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => step(a, 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => step(a, -1)); }
    else if (e.key === "Home") { e.preventDefault(); setActive(step(-1, 1)); }
    else if (e.key === "End") { e.preventDefault(); setActive(step(options.length, -1)); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choose(options[active]); }
    else if (e.key === "Escape" || e.key === "Tab") { if (e.key === "Escape") e.preventDefault(); close(e.key === "Escape"); }
    else if (e.key.length === 1) {
      const k = e.key.toLowerCase();
      const i = options.findIndex((o, j) => j > active && !o.disabled && o.text.trim().toLowerCase().startsWith(k));
      const first = options.findIndex((o) => !o.disabled && o.text.trim().toLowerCase().startsWith(k));
      if (i >= 0 || first >= 0) setActive(i >= 0 ? i : first);
    }
  };

  return (
    <>
      <button ref={button} type="button" id={id} disabled={disabled} onClick={() => (open ? close() : show())} onKeyDown={onKey}
        role="combobox" aria-haspopup="listbox" aria-expanded={open} aria-controls={open ? listId : undefined}
        aria-label={rest["aria-label"]} title={rest.title ?? selected?.text}
        className={cn(inputClass, "relative flex cursor-pointer items-center pr-9 text-left disabled:cursor-not-allowed disabled:opacity-60",
          open && "border-brand-500 ring-2 ring-brand-500/20", className)}>
        <span className="min-w-0 flex-1 truncate">{selected?.label ?? <span className="text-neutral-400">{current || t("Choose…")}</span>}</span>
        <svg className={cn("pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-neutral-400 transition-transform", open && "rotate-180")} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="m7 10 5 5 5-5" /></svg>
      </button>
      {open && pos && createPortal(
        <ul ref={list} id={listId} role="listbox" aria-activedescendant={`${listId}-${active}`}
          style={{ position: "fixed", left: pos.left, minWidth: pos.width, maxWidth: Math.max(pos.width, 420), top: pos.top, bottom: pos.bottom, maxHeight: pos.maxHeight }}
          className="scroll-thin z-[1000] overflow-y-auto rounded-xl border border-neutral-200 bg-white p-1 text-sm shadow-xl shadow-black/10">
          {options.map((o, i) => (
            <li key={`${o.value}-${i}`} id={`${listId}-${i}`} data-i={i} role="option" aria-selected={o.value === current} aria-disabled={o.disabled || undefined}
              onPointerEnter={() => !o.disabled && setActive(i)} onClick={() => choose(o)}
              className={cn("flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2",
                i === active && !o.disabled && "bg-neutral-100",
                o.value === current && "font-semibold text-brand-700",
                o.disabled && "cursor-default opacity-50")}>
              <span className="min-w-0 flex-1">{o.label}</span>
              {o.value === current && <IconCheck size={15} className="shrink-0 text-brand-600" />}
            </li>
          ))}
        </ul>,
        document.body,
      )}
    </>
  );
}

export function Check({ checked, onChange, title, hint, disabled }: { checked: boolean; onChange: (v: boolean) => void; title: string; hint?: string; disabled?: boolean }) {
  return (
    <label className={cn("flex cursor-pointer items-start gap-3 py-1", disabled && "cursor-default opacity-60")}>
      <input type="checkbox" className="mt-0.5 size-4 shrink-0" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span className="flex flex-col gap-0.5">
        <span className="text-sm font-semibold">{title}</span>
        {hint && <span className="text-xs text-neutral-500">{hint}</span>}
      </span>
    </label>
  );
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={cn("relative h-6 w-11 shrink-0 rounded-full transition-colors", checked ? "bg-emerald-500" : "bg-neutral-300")}
    >
      <motion.span layout transition={{ type: "spring", stiffness: 600, damping: 35 }}
        className={cn("absolute top-1 size-4 rounded-full bg-white shadow", checked ? "right-1" : "left-1")} />
    </button>
  );
}

/** A labelled row with a switch on the right, used for on/off settings inside a card. */
export function SwitchRow({ title, hint, checked, onChange }: { title: string; hint: React.ReactNode; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-start justify-between gap-4 rounded-lg border border-neutral-200 px-3 py-2.5">
      <div className="text-sm">
        <div className="font-semibold">{title}</div>
        <div className="text-xs text-neutral-500">{hint}</div>
      </div>
      <Switch checked={checked} onChange={onChange} label={title} />
    </div>
  );
}

/** A small heading that splits one card into parts. */
export function SubHead({ children }: { children: React.ReactNode }) {
  return <h3 className="border-t border-neutral-200 pt-4 text-xs font-bold tracking-wide text-neutral-500 uppercase">{children}</h3>;
}

export function Progress({ value, className }: { value: number | null; className?: string }) {
  return (
    <div className={cn("h-1.5 overflow-hidden rounded-full bg-neutral-200", className)}>
      {value == null
        ? <div className="h-full w-1/3 animate-slide rounded-full bg-brand-500" />
        : <motion.div className="h-full rounded-full bg-brand-500" animate={{ width: `${Math.round(value * 100)}%` }} transition={{ duration: 0.3 }} />}
    </div>
  );
}

/** A panel with Aceternity's glowing border that follows the pointer. Cards stay calm: no ornaments. */
export function Card({ className, children, glow = true }: { className?: string; children: React.ReactNode; glow?: boolean }) {
  return (
    <div className="relative rounded-2xl border border-neutral-200 p-px">
      {glow && <GlowingEffect spread={36} glow proximity={56} inactiveZone={0.05} borderWidth={1.5} disabled={false} />}
      <div className={cn("relative h-full rounded-[15px] bg-white p-4 shadow-sm", className)}>
        {children}
      </div>
    </div>
  );
}

/** How wide a page may grow: forms read best narrow, lists a little wider, grids widest (the editor is full width). */
export const PAGE = {
  form: "mx-auto flex w-full max-w-4xl flex-col gap-5 px-4 py-5 sm:px-6 lg:py-7",
  list: "mx-auto flex w-full max-w-5xl flex-col gap-5 px-4 py-5 sm:px-6 lg:py-7",
  grid: "mx-auto flex w-full max-w-6xl flex-col gap-5 px-4 py-5 sm:px-6 lg:py-7",
} as const;

/** The same title row on every page: a plain title, one short line of explanation, actions on the right. */
export function PageHeader({ title, description, actions }: { title: React.ReactNode; description?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="flex min-w-0 flex-col gap-1">
        <h1 className="min-w-0 text-xl font-semibold tracking-tight text-neutral-900 [overflow-wrap:anywhere]">{title}</h1>
        {description && <p className="max-w-2xl text-sm text-neutral-500">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

/** What a page or list shows when it has nothing in it: an icon, what's missing, why, and the next step. */
export function EmptyState({ icon, title, children, actions, compact, tone = "brand", className }: {
  icon: React.ReactNode; title: React.ReactNode; children?: React.ReactNode; actions?: React.ReactNode;
  /** Smaller, for a list inside a card. */
  compact?: boolean;
  /** ok: good news, such as nothing failed. */
  tone?: "brand" | "ok";
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center text-center", compact ? "gap-2.5 px-4 py-8" : "gap-4 px-6 py-14", className)}>
      <div className="relative">
        <div aria-hidden className={cn("absolute -inset-4 rounded-full blur-2xl", tone === "ok" ? "bg-emerald-500/15" : "bg-brand-500/15")} />
        <div className={cn("relative grid place-items-center border bg-white shadow-sm",
          compact ? "size-11 rounded-xl [&_svg]:size-5" : "size-14 rounded-2xl [&_svg]:size-7",
          tone === "ok" ? "border-emerald-500/20 text-emerald-600" : "border-brand-500/20 text-brand-600")}>
          {icon}
        </div>
      </div>
      <div className="flex max-w-md flex-col gap-1">
        <h3 className={cn("font-semibold text-neutral-900", compact ? "text-sm" : "text-base")}>{title}</h3>
        {children && <p className="text-[13px] leading-relaxed text-neutral-500">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center justify-center gap-2">{actions}</div>}
    </div>
  );
}

export function Dot({ className }: { className?: string }) {
  return <span className={cn("inline-block size-2 shrink-0 rounded-full", className)} />;
}

export function Kbd({ children }: { children: React.ReactNode }) {
  return <kbd className="rounded-md border border-b-2 border-neutral-300 bg-neutral-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold">{children}</kbd>;
}

/** Popover anchored to a button; closes on outside click or Escape. */
export function Popover({ anchor, open, onClose, children, align = "end", className }: {
  anchor: React.RefObject<HTMLElement | null>; open: boolean; onClose: () => void; children: React.ReactNode; align?: "start" | "end"; className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);
  useLayoutEffect(() => {
    if (!open || !anchor.current || !ref.current) return;
    const r = anchor.current.getBoundingClientRect(), w = ref.current.offsetWidth, h = ref.current.offsetHeight;
    const left = Math.max(8, Math.min(align === "end" ? r.right - w : r.left, innerWidth - w - 8));
    const below = r.bottom + 6;
    setPos({ left, top: below + h > innerHeight - 8 && r.top - h - 6 > 8 ? r.top - h - 6 : below });
  }, [open, anchor, align]);
  useEffect(() => {
    if (!open) return;
    const down = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node) && !anchor.current?.contains(e.target as Node)) onClose();
    };
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("pointerdown", down, true);
    document.addEventListener("keydown", key, true);
    addEventListener("resize", onClose);
    return () => {
      document.removeEventListener("pointerdown", down, true);
      document.removeEventListener("keydown", key, true);
      removeEventListener("resize", onClose);
    };
  }, [open, onClose, anchor]);
  if (!open) return null;
  return createPortal(
    <motion.div
      ref={ref}
      role="dialog"
      initial={{ opacity: 0, y: -4 }}
      animate={{ opacity: 1, y: 0 }}
      style={{ position: "fixed", top: pos?.top ?? -9999, left: pos?.left ?? -9999 }}
      className={cn("scroll-thin z-50 max-h-[calc(100vh-24px)] overflow-auto rounded-xl border border-neutral-200 bg-white shadow-2xl shadow-black/10", className)}
    >
      {children}
    </motion.div>,
    document.body,
  );
}

export function MenuItem({ icon, children, onClick, danger, disabled, href }: {
  icon?: React.ReactNode; children: React.ReactNode; onClick?: () => void; danger?: boolean; disabled?: boolean; href?: string;
}) {
  const cls = cn(
    "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm font-medium transition-colors hover:bg-neutral-100 disabled:pointer-events-none disabled:opacity-40 [&_svg]:size-4 [&_svg]:text-neutral-500",
    danger && "text-red-600 [&_svg]:!text-current",
  );
  if (href) return <a className={cls} href={href} download role="menuitem">{icon}{children}</a>;
  return <button type="button" role="menuitem" className={cls} onClick={onClick} disabled={disabled}>{icon}{children}</button>;
}

export type ToastKind = "ok" | "err" | "warn" | "info";
export type ToastItem = { id: number; kind: ToastKind; message: string; action?: { label: string; run: () => void } };
type ToastApi = { toast: (message: string, kind?: ToastKind, action?: ToastItem["action"]) => void; dismiss: (id: number) => void };

const ToastCtx = createContext<ToastApi>({ toast: () => {}, dismiss: () => {} });
export const useToast = () => useContext(ToastCtx);

/** Holds the toasts and draws them (bottom right). Wrap the app once. */
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const next = useRef(1);
  const dismiss = useCallback((id: number) => setToasts((ts) => ts.filter((x) => x.id !== id)), []);
  const toast = useCallback<ToastApi["toast"]>((message, kind = "info", action) => {
    const id = next.current++;
    setToasts((ts) => [...ts, { id, kind, message, action }]);
    setTimeout(() => dismiss(id), kind === "err" ? 9000 : 5000);
  }, [dismiss]);
  return (
    <ToastCtx.Provider value={{ toast, dismiss }}>
      {children}
      <Toasts toasts={toasts} dismiss={dismiss} />
    </ToastCtx.Provider>
  );
}

/** One toast. Dark even in light mode, so it stands out over any page. */
export function Toast({ item, onDismiss }: { item: ToastItem; onDismiss: () => void }) {
  const { t } = useI18n();
  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 12, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: 8 }}
      role={item.kind === "err" ? "alert" : "status"}
      className="pointer-events-auto flex items-start gap-3 rounded-xl border border-neutral-800 bg-neutral-900 px-4 py-3 text-sm text-neutral-100 shadow-2xl"
    >
      <span className={cn("mt-0.5", item.kind === "ok" ? "text-emerald-400" : item.kind === "err" ? "text-red-400" : item.kind === "warn" ? "text-amber-400" : "text-sky-400")}>
        {item.kind === "ok" ? <IconCheck size={18} /> : <IconAlertCircle size={18} />}
      </span>
      <span className="flex-1 whitespace-pre-line">{item.message}</span>
      {item.action && (
        <button type="button" className="font-bold underline" onClick={() => { item.action!.run(); onDismiss(); }}>{item.action.label}</button>
      )}
      <button type="button" aria-label={t("Dismiss")} className="opacity-60 hover:opacity-100" onClick={onDismiss}><IconX size={16} /></button>
    </motion.div>
  );
}

export function Toasts({ toasts, dismiss }: { toasts: ToastItem[]; dismiss: (id: number) => void }) {
  return (
    <div className="pointer-events-none fixed right-4 bottom-4 z-[60] flex w-[min(420px,calc(100vw-32px))] flex-col gap-2" aria-live="polite">
      <AnimatePresence>
        {toasts.map((item) => <Toast key={item.id} item={item} onDismiss={() => dismiss(item.id)} />)}
      </AnimatePresence>
    </div>
  );
}

/** A small tinted label, e.g. a status. */
export function Badge({ children, tone = "neutral", className }: {
  children: React.ReactNode; tone?: "neutral" | "running" | "review" | "done" | "error" | "brand"; className?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold",
      tone === "neutral" && "bg-neutral-500/10 text-neutral-600",
      tone === "running" && "bg-sky-500/10 text-sky-700",
      tone === "review" && "bg-amber-500/10 text-amber-700",
      tone === "done" && "bg-emerald-500/10 text-emerald-700",
      tone === "error" && "bg-red-500/10 text-red-700",
      tone === "brand" && "bg-brand-500/10 text-brand-700",
      className)}>
      {children}
    </span>
  );
}

/** A centred dialog over a blurred backdrop; closes on Escape or a click outside. */
export function Modal({ open, onClose, title, children, className }: {
  open: boolean; onClose: () => void; title: React.ReactNode; children: React.ReactNode; className?: string;
}) {
  const titleId = useId();
  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [open, onClose]);
  return (
    <AnimatePresence>
      {open && (
        <motion.div role="dialog" aria-modal="true" aria-labelledby={titleId}
          className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-4 backdrop-blur-sm"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          onClick={(e) => e.target === e.currentTarget && onClose()}>
          <motion.div initial={{ opacity: 0, y: 14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 8 }}
            className={cn("w-full max-w-md rounded-2xl border border-neutral-200 bg-white p-6 shadow-xl", className)}>
            <h2 id={titleId} className="mb-4 text-base font-semibold">{title}</h2>
            {children}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
