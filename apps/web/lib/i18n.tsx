"use client";

// The UI in English or Khmer. Every label goes through `t("English text")`: the English is the key and
// lib/i18n/km.ts holds the Khmer for it. A text with no Khmer yet shows in English, never blank.
//
//   const { t, num } = useI18n();
//   t("Settings")                          → "ការកំណត់" in km
//   t("Checked {when}", { when: "today" }) → placeholders filled in
//   num(2026)                              → "២០២៦" in km

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { KM } from "./i18n/km";

export type Lang = "en" | "km";
export const LANGUAGES: [Lang, string][] = [["en", "English"], ["km", "ខ្មែរ"]];
type Vars = Record<string, string | number | null | undefined>;

const STORAGE_KEY = "tf.lang";
const KHMER_DIGITS = "០១២៣៤៥៦៧៨៩";

/** The label in `lang`; falls back to the English text when there is no translation (or it is empty). */
export function translate(lang: Lang, en: string, vars?: Vars): string {
  let s = (lang === "km" && KM[en]) || en;
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k] ?? "") : m));
  return s;
}

/** Khmer digits (០–៩) when Khmer is on. */
export function formatNumber(lang: Lang, n: number | string): string {
  const s = String(n);
  return lang === "km" ? s.replace(/\d/g, (d) => KHMER_DIGITS[Number(d)]) : s;
}

export type I18n = {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (en: string, vars?: Vars) => string;
  num: (n: number | string) => string;
};

const make = (lang: Lang, setLang: (l: Lang) => void): I18n => ({
  lang,
  setLang,
  t: (en, vars) => translate(lang, en, vars),
  num: (n) => formatNumber(lang, n),
});

// Outside a provider (e.g. a component rendered alone in a test) everything is English.
const Ctx = createContext<I18n>(make("en", () => {}));
export const useI18n = () => useContext(Ctx);

function applyToDocument(l: Lang) {
  if (typeof document !== "undefined") document.documentElement.lang = l;
}

/**
 * `lang` fixes the starting language (e.g. the signed-in user's choice); without it the last choice made in this
 * browser is used, else English.
 */
export function I18nProvider({ lang: initial, children }: { lang?: Lang; children: React.ReactNode }) {
  const [lang, setState] = useState<Lang>(initial ?? "en");

  useEffect(() => {
    if (initial) return;
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === "km" || saved === "en") setState(saved);
    } catch {}
  }, [initial]);

  useEffect(() => applyToDocument(lang), [lang]);

  const setLang = useCallback((l: Lang) => {
    applyToDocument(l);
    setState(l);
    try { localStorage.setItem(STORAGE_KEY, l); } catch {}
  }, []);

  const value = useMemo(() => make(lang, setLang), [lang, setLang]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
