---
name: khmer-ui
description: Use whenever building or changing any UI in apps/web (pages, components, styles, copy). Defines this project's Khmer-vibe light-mode design system, derived from the user's khmer-dubber-tauri app.
---

# Khmer-vibe UI on a light blueprint theme (light mode only)

Derived from the Khmer Dubber app (`app/globals.css`, `components/kit.tsx`,
`components/romduol.tsx`, `components/ui/sidebar.tsx`, `components/ui/glowing-effect.tsx`). Reuse our copies in
`apps/web/components/` — do not invent a parallel style.

## Stack
Tailwind CSS v4 (`@import "tailwindcss"` + `@theme`, no tailwind.config), own kit in `components/kit.tsx` (not shadcn),
`clsx` + `tailwind-merge` via `cn()`, `motion/react` for animation, `@tabler/icons-react` for icons.

## Tokens
- Palette = the author's portfolio blueprint theme, in light mode. Brand (blueprint blue): `brand-50 #eef7ff · 100 #d9edff · 200 #bce0ff · 300 #8fd0ff · 400 #5cb6f3 · 500 #2f93e0 · 600 #1b74c2 · 700 #175d9c · 800 #154c7e · 900 #0e2545 · 950 #0a1d38`
- Accent (coral "redline"): `accent-50 #fff4f0 · 100 #ffe4db · 300 #ffb39f · 400 #ff8a6b · 500 #f2694a · 600 #d4512f · 700 #b03f22` — use sparingly (highlights, the logo's centre dot, annotations)
- Neutrals are navy-tinted (`neutral-50 #f6f9fd … 400 #9db3d4 · 500 #5b7193 … 900 #0e2545 · 950 #0a1d38`), so neutral text reads as navy ink
- Surfaces: body `bg-paper` (#e6effa blueprint paper with a fine 24px/96px blue grid, set in globals.css) `text-neutral-900`; cards/inputs `bg-white`; borders `border-neutral-200`;
  secondary text `text-neutral-500`; labels `text-neutral-700`; sidebar `bg-neutral-100/80 border-r border-neutral-200`
- Focus: `outline-brand-500`; inputs `focus:border-brand-500 focus:ring-4 focus:ring-brand-500/15`; selection `bg-brand-300/40`; `.blueprint-grid` utility for extra grid panels
- Status: queued neutral-400 · running sky-500 `animate-shimmer` · review amber-500 · done emerald-500 · error red-500
- Romduol gold/cream: cream `#fff6d8 #fbf0c8 #f3dd9a`, gold `#d9b25c #e2bf66`, stroke `#b98d35`, leaf `#8fae62 #6f8a4a`

## Type
- `html{font-size:15px}`; sans stack ends with "Noto Sans Khmer"; `font-khmer` utility = "Noto Sans Khmer","Khmer OS",sans-serif
- Noto Sans Khmer is bundled in `public/fonts/` with `unicode-range:U+1780-17FF,U+19E0-19FF,U+200B-200D,U+25CC`
- `html[lang="km"]`: Khmer first in the stack, text `line-height:1.6`
- Page h1 `text-xl font-semibold tracking-tight` · section label `text-[11px] font-bold tracking-widest uppercase text-neutral-500`
  · field label `text-[13px] font-semibold` · body `text-sm` · hint `text-xs text-neutral-500`

## Components (from kit)
- Button `rounded-lg font-semibold`, sizes `h-8 px-3 text-xs` / `h-9 px-3.5 text-sm` / `h-11 px-5 text-[15px]`;
  primary `bg-brand-600 text-white shadow-sm shadow-brand-900/30 hover:bg-brand-700`; secondary `border border-neutral-200 bg-white hover:bg-neutral-50`;
  ghost `text-neutral-600 hover:bg-neutral-100`; danger `text-red-600 hover:bg-red-50`
- Input `h-10 rounded-lg border border-neutral-200 bg-white px-3 text-sm placeholder:text-neutral-400`
- Card: outer `rounded-2xl border border-neutral-200 p-px` + GlowingEffect, inner `rounded-[15px] bg-white p-4 shadow-sm`. Cards stay calm — no ornaments.
- Modal: backdrop `bg-black/50 backdrop-blur-sm`, panel `max-w-md rounded-2xl border bg-white p-6 shadow-xl`
- Badge `rounded-full px-2 py-0.5 text-[11px] font-semibold` tinted (`bg-amber-500/10 text-amber-700`); Switch on `bg-emerald-500`
- Toast is dark even in light mode: `rounded-xl bg-neutral-900 text-neutral-100 shadow-2xl`
- EmptyState: icon tile `size-14 rounded-2xl border-brand-500/20 text-brand-600` over a `bg-brand-500/15 blur-2xl` halo

## Khmer motifs (restrained)
- Logo: never the letter ក. Always use `<LogoMark/>` / `<Logo/>` from `components/logo.tsx` ("Romduol Flow": tile `bg-gradient-to-br from-brand-600 to-brand-950 shadow-lg shadow-brand-900/30`, white petals + workflow dots, coral `#ff8a6b` centre dot)
- Romduol (រំដួល) flower SVG (`Romduol`, `RomduolSprig`, `RomduolCorner`) only on welcome, empty states, wizard finish, celebration moments.
- Khmer sub-labels and kickers only in Khmer mode: always `<KmSub>` (renders nothing in English), e.g. `<KmSub className="text-[11px] text-neutral-500">`; never a raw `lang="km"` span. English mode shows no Khmer except the ខ្មែរ toggle
  on welcome screens (`font-khmer text-sm text-brand-600`). Use `t()` / `num()` from `lib/i18n` (Khmer numerals ០–៩ in km).

## Layout & motion
Left sidebar (264px, collapses to 68px rail, Ctrl+B), no top header, logo + name at sidebar top. Nav item `rounded-xl px-2 py-2 hover:bg-neutral-200/60`,
active `bg-white shadow-sm ring-1 ring-neutral-200`. Content `max-w-5xl px-4 py-5 sm:px-6 lg:py-7 gap-5`.
Entrances: opacity 0→1, y 14→0, scale .98→1, stagger ~0.06s. Respect `prefers-reduced-motion`. Hidden scrollbars.

## Don'ts
No `dark:` classes or theme toggle (stage 1 is light only). No heavy Angkor imagery/textures. No ML jargon in default copy.
