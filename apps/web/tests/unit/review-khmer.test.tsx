import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { FILTERS, ISSUE, ROLE_LABEL } from "@/components/review/labels";
import { KM } from "@/lib/i18n/km";

const dir = join(__dirname, "../../components/review");
const source = readdirSync(dir).map((f) => readFileSync(join(dir, f), "utf8")).join("\n");

describe("review screen in Khmer", () => {
  it("every label has Khmer", () => {
    const keys = new Set<string>([
      ...[...source.matchAll(/\bt\(\s*"((?:[^"\\]|\\.)*)"/g)].map((m) => m[1]),
      ...Object.values(ROLE_LABEL),
      ...Object.values(ISSUE).flatMap((i) => [i.label, i.hint]),
      ...FILTERS.map((f) => f.label),
    ]);
    // Keyboard help and empty-state texts are passed to t() through a variable.
    for (const m of source.matchAll(/\],\s*"([^"]+)"\]/g)) keys.add(m[1]);
    for (const m of source.matchAll(/[?:]\s*"([A-Z][a-z][^"]*)"/g)) keys.add(m[1]);
    const missing = [...keys].filter((k) => !KM[k]);
    expect(missing).toEqual([]);
  });
});
