"use client";

// English / ខ្មែរ switch. The choice is kept in this browser (lib/i18n).

import { cn } from "@/lib/cn";
import { LANGUAGES, useI18n } from "@/lib/i18n";

export function LangToggle({ className }: { className?: string }) {
  const { lang, setLang } = useI18n();
  return (
    <div role="group" aria-label="Language" className={cn("inline-flex rounded-lg border border-neutral-200 bg-white p-0.5", className)}>
      {LANGUAGES.map(([code, name]) => (
        <button key={code} type="button" aria-pressed={lang === code} onClick={() => setLang(code)}
          className={cn("h-7 rounded-md px-2.5 text-xs font-semibold transition-colors",
            code === "km" && "font-khmer",
            lang === code ? "bg-brand-600 text-white shadow-sm" : "text-neutral-600 hover:bg-neutral-100")}>
          {name}
        </button>
      ))}
    </div>
  );
}
