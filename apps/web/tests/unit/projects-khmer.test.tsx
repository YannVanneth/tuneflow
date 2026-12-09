// Every sentence the project page, the AI helper and "New project" show has Khmer, with the same placeholders.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { KM } from "@/lib/i18n/km";
import { KM_PROJECTS } from "@/lib/i18n/km-projects";

const root = join(__dirname, "../..");
const files = [
  ...readdirSync(join(root, "components/projects")).map((f) => join(root, "components/projects", f)),
  join(root, "app/(app)/projects/[id]/page.tsx"),
  join(root, "app/(app)/projects/new/page.tsx"),
].filter((f) => /\.tsx?$/.test(f));
const source = files.map((f) => readFileSync(f, "utf8")).join("\n");
const literals = new Set<string>([
  ...[...source.matchAll(/\bt\(\s*"([^"]+)"/g)].map((m) => m[1]),
  ...[...source.matchAll(/\bt\([^()"]*\?\s*"([^"]+)"\s*:\s*"([^"]+)"\)/g)].flatMap((m) => [m[1], m[2]]),
  ...[...(/SUGGESTIONS = \[([^\]]*)\]/.exec(source)?.[1] ?? "").matchAll(/"([^"]+)"/g)].map((m) => m[1]),
  ...[...source.matchAll(/: "(Something went wrong with the AI helper[^"]+)"/g)].map((m) => m[1]),
]);

describe("project page in Khmer", () => {
  it("finds the project page strings", () => {
    expect(literals.size).toBeGreaterThan(40);
  });

  it.each([...literals])("has Khmer for %s", (en) => {
    expect(KM[en], en).toBeTruthy();
  });

  it("keeps the placeholders", () => {
    const names = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join(",");
    for (const [en, km] of Object.entries(KM_PROJECTS)) expect(names(km), en).toBe(names(en));
  });
});
