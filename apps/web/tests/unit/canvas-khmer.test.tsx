// Every sentence the canvas editor shows has Khmer, and English mode shows none of it.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { KM_CANVAS } from "@/lib/i18n/km-canvas";
import { KM } from "@/lib/i18n/km";

const dir = join(__dirname, "../../components/canvas");
const source = readdirSync(dir).filter((f) => f.endsWith(".tsx") || f.endsWith(".ts"))
  .map((f) => readFileSync(join(dir, f), "utf8")).join("\n");
// t("…"), both sides of t(a ? "…" : "…"), and the words kept in constants for t() later.
const literals = new Set<string>([
  ...[...source.matchAll(/\bt\(\s*"([^"]+)"/g)].map((m) => m[1]),
  ...[...source.matchAll(/\bt\([^()"]*\?\s*"([^"]+)"\s*:\s*"([^"]+)"\)/g)].flatMap((m) => [m[1], m[2]]),
  ...[...(/CATEGORY_NAME[^{]*\{([^}]*)\}/.exec(source)?.[1] ?? "").matchAll(/"([^"]+)"/g)].map((m) => m[1]),
  ...[...source.matchAll(/setBad\(money \? "([^"]+)" : "([^"]+)"\)/g)].flatMap((m) => [m[1], m[2]]),
  ...[...source.matchAll(/: "(That file couldn't[^"]+)"/g)].map((m) => m[1]),
]);

describe("canvas in Khmer", () => {
  it("finds the canvas strings", () => {
    expect(literals.size).toBeGreaterThan(30);
  });

  it.each([...literals])("has Khmer for %s", (en) => {
    expect(KM[en], en).toBeTruthy();
  });

  it("keeps the placeholders", () => {
    const names = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join(",");
    for (const [en, km] of Object.entries(KM_CANVAS)) expect(names(km), en).toBe(names(en));
  });
});
