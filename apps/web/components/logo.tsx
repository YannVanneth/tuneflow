// The app's logo, "Romduol Flow": three Romduol (រំដួល) petals, with a dot at each petal tip joined into a triangle.
// The petals are the flower; the dots and lines are a workflow graph. Change the logo here only: every place that
// shows the mark uses <LogoMark/>. The favicon (app/icon.svg) draws the same geometry on the same tile.

import { KmSub } from "@/components/kit";
import { cn } from "@/lib/cn";
import { PRODUCT_NAME, PRODUCT_NAME_KM } from "@/lib/brand";

// Geometry in a -50..50 box. The petal is romduol.tsx's outer petal, scaled to 0.66 so its tip ends at r≈30.
const PETAL = "M0 0 C-17 -9 -19 -33 0 -46 C19 -33 17 -9 0 0Z";
const R = 34; // radius of the graph's nodes
const NODES = [0, 120, 240].map((a) => {
  const rad = ((a - 90) * Math.PI) / 180;
  return [+(R * Math.cos(rad)).toFixed(2), +(R * Math.sin(rad)).toFixed(2)] as const;
});

/** The white mark alone, for placing on a brand-coloured surface. */
export function LogoGlyph({ className, size }: { className?: string; size?: number }) {
  const [a, b, c] = NODES;
  return (
    <svg viewBox="-50 -50 100 100" width={size} height={size} className={className} aria-hidden="true" fill="none">
      <path d={`M${a[0]} ${a[1]} L${b[0]} ${b[1]} L${c[0]} ${c[1]}Z`} stroke="#fff" strokeOpacity=".7" strokeWidth="4.5" strokeLinejoin="round" />
      {[0, 120, 240].map((r) => (
        <path key={r} d={PETAL} transform={`rotate(${r}) scale(.66)`} fill="#fff" />
      ))}
      <circle r="5" fill="#ff8a6b" />
      {NODES.map(([x, y]) => (
        <circle key={`${x},${y}`} cx={x} cy={y} r="7" fill="#fff" />
      ))}
    </svg>
  );
}

/** The app mark: the glyph on the brand-gradient tile. */
export function LogoMark({ size = 32, className }: { size?: number; className?: string }) {
  return (
    <span
      className={cn(
        "grid shrink-0 place-items-center bg-gradient-to-br from-brand-600 to-brand-950 shadow-lg shadow-brand-900/30",
        size >= 24 ? "rounded-lg" : "rounded-[25%]",
        className,
      )}
      style={{ width: size, height: size }}
    >
      <LogoGlyph size={Math.round(size * 0.8)} />
    </span>
  );
}

/** The mark with the product name (and its Khmer name while the app is in Khmer). */
export function Logo({ withName = true, size = 32, className }: { withName?: boolean; size?: number; className?: string }) {
  return (
    <span className={cn("inline-flex min-w-0 items-center gap-2.5", className)}>
      <LogoMark size={size} />
      {withName && (
        <span className="flex min-w-0 flex-col leading-tight">
          <span className="truncate text-[15px] font-bold text-neutral-900">{PRODUCT_NAME}</span>
          <KmSub className="truncate text-[11px] text-neutral-500">{PRODUCT_NAME_KM}</KmSub>
        </span>
      )}
    </span>
  );
}
