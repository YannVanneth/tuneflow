// Parse a dollar amount typed by a person. Blank means "no value" (never $0); anything that
// isn't a finite number of 0 or more is rejected, so 1e999 can't sneak through as Infinity.

export type Dollars = { ok: true; value: number | null } | { ok: false };

export function parseDollars(input: string): Dollars {
  const s = input.trim();
  if (s === "") return { ok: true, value: null };
  if (!/^\d+(\.\d+)?$/.test(s)) return { ok: false };
  const value = Number(s);
  return Number.isFinite(value) && value >= 0 ? { ok: true, value } : { ok: false };
}
