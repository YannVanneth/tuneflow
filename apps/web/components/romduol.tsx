// Romduol (រំដួល, Mitrella mesnyi) — Cambodia's national flower: three broad cream outer petals and three inner
// petals curling into a small dome. Drawn as SVG for use as a quiet ornament on cards.

import { useId } from "react";
import { cn } from "@/lib/cn";

const OUTER = "M0 0 C-17 -9 -19 -33 0 -46 C19 -33 17 -9 0 0Z";
const INNER = "M0 0 C-10 -5 -12 -20 0 -28 C12 -20 10 -5 0 0Z";

/** One flower seen from above. */
export function Romduol({ className, size = 48 }: { className?: string; size?: number }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg viewBox="-50 -50 100 100" width={size} height={size} className={className} aria-hidden="true">
      <defs>
        <radialGradient id={`o${id}`} cx="0" cy="-10" r="48" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fff6d8" />
          <stop offset="0.7" stopColor="#f3dd9a" />
          <stop offset="1" stopColor="#d9b25c" />
        </radialGradient>
        <radialGradient id="rd-dome" cx="-3" cy="-5" r="14" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fffbea" />
          <stop offset="1" stopColor="#e2bf66" />
        </radialGradient>
        <radialGradient id={`i${id}`} cx="0" cy="-6" r="30" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fffbea" />
          <stop offset="1" stopColor="#ecd185" />
        </radialGradient>
      </defs>
      {[0, 120, 240].map((r) => (
        <g key={r} transform={`rotate(${r})`}>
          <path d={OUTER} fill={`url(#o${id})`} stroke="#b98d35" strokeWidth="1.2" strokeOpacity=".55" />
          <path d="M0 -4 L0 -38" stroke="#c39a45" strokeWidth=".9" strokeOpacity=".45" strokeLinecap="round" />
        </g>
      ))}
      {[60, 180, 300].map((r) => (
        <path key={r} d={INNER} transform={`rotate(${r})`} fill={`url(#i${id})`} stroke="#b98d35" strokeWidth="1" strokeOpacity=".5" />
      ))}
      <circle r="12" fill="url(#rd-dome)" stroke="#b98d35" strokeWidth="1" strokeOpacity=".45" />
      <path d="M-7 -6 Q0 -11 7 -6" stroke="#fffbea" strokeWidth="2" strokeLinecap="round" fill="none" opacity=".8" />
      <circle r="2.4" fill="#a8792a" opacity=".55" />
    </svg>
  );
}

/** A sprig — open flower, a closed bud and a leaf — for card corners. */
export function RomduolSprig({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 160 160" className={className} aria-hidden="true">
      <defs>
        <radialGradient id="rd-dome" cx="-3" cy="-5" r="14" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#fffbea" />
          <stop offset="1" stopColor="#e2bf66" />
        </radialGradient>
      </defs>
      <g stroke="#6f8a4a" strokeWidth="2.2" strokeLinecap="round" fill="none" opacity=".75">
        <path d="M150 10 C120 40 100 62 72 76" />
        <path d="M118 42 C113 62 107 78 100 90" />
      </g>
      {/* leaf */}
      <g transform="translate(124 36) rotate(150)">
        <path d="M0 0 C14 -10 40 -8 54 0 C40 8 14 10 0 0Z" fill="#8fae62" fillOpacity=".55" stroke="#5f7d3c" strokeOpacity=".6" strokeWidth="1.2" />
        <path d="M2 0 L50 0" stroke="#5f7d3c" strokeOpacity=".5" strokeWidth="1" />
      </g>
      {/* bud: the petals stay curled shut */}
      <g transform="translate(100 94)">
        <ellipse rx="10" ry="12" fill="#f1d98f" stroke="#b98d35" strokeOpacity=".55" strokeWidth="1.2" />
        <path d="M-6 -9 C-2 -2 -2 6 -4 11 M6 -9 C2 -2 2 6 4 11" stroke="#b98d35" strokeOpacity=".45" strokeWidth="1" fill="none" />
      </g>
      <g transform="translate(66 80) rotate(-12) scale(0.68)">
        <Petals />
      </g>
    </svg>
  );
}

function Petals() {
  return (
    <>
      {[0, 120, 240].map((r) => (
        <g key={r} transform={`rotate(${r})`}>
          <path d={OUTER} fill="#f4df9e" stroke="#b98d35" strokeWidth="1.4" strokeOpacity=".55" />
          <path d="M0 -4 L0 -38" stroke="#c39a45" strokeWidth="1" strokeOpacity=".45" strokeLinecap="round" />
        </g>
      ))}
      {[60, 180, 300].map((r) => (
        <path key={r} d={INNER} transform={`rotate(${r})`} fill="#fbf0c8" stroke="#b98d35" strokeWidth="1.2" strokeOpacity=".5" />
      ))}
      <circle r="12" fill="url(#rd-dome)" stroke="#b98d35" strokeWidth="1" strokeOpacity=".45" />
      <path d="M-7 -6 Q0 -11 7 -6" stroke="#fffbea" strokeWidth="2" strokeLinecap="round" fill="none" opacity=".8" />
      <circle r="2.4" fill="#a8792a" opacity=".55" />
    </>
  );
}

/** Corner placement used by Card's `ornament` prop. */
export function RomduolCorner({ className }: { className?: string }) {
  return (
    <RomduolSprig className={cn("pointer-events-none absolute -top-5 -right-5 size-40 opacity-85 select-none", className)} />
  );
}
