// Sentences the API sends that the web shows as they are (build errors, price explanations, build route
// messages, Autopilot's explanations) must have Khmer. The list is kept up to date by apps/api/tests/test_server_strings.py.
import { describe, expect, it } from "vitest";
import { translate } from "@/lib/i18n";
import { KM } from "@/lib/i18n/km";
import list from "../fixtures/server-strings.json";

const all: string[] = [...list.build_errors, ...list.estimate_explanations, ...list.build_routes, ...list.autopilot];

describe("server sentences in Khmer", () => {
  it.each(all)("has Khmer for %s", (en) => {
    expect(KM[en], en).toBeTruthy();
  });

  it("keeps the same placeholders in the Khmer", () => {
    const names = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join(",");
    for (const en of all.filter((s) => s.includes("{"))) expect(names(KM[en] ?? ""), en).toBe(names(en));
  });

  it("translates a filled-in sentence by its template", () => {
    const en = "About 5 examples from each of 4 parts of your files (6 pages in all).";
    const km = translate("km", en);
    expect(km).not.toBe(en);
    expect(km).toContain("៥");
    expect(translate("en", en)).toBe(en);
    const priced = translate("km", "The AI model claude-haiku-5-5 writes the examples. It stops before the cost would go over $0.12.");
    expect(priced).toContain("claude-haiku-5-5");
    expect(priced).toContain("$០.១២");
  });

  it("translates a filled-in Autopilot sentence by its template", () => {
    const km = translate("km", "Going over your examples 2 times instead of 3 so the training fits your budget.");
    expect(km).toContain("២ ដង");
    expect(km).toContain("៣ ដង");
    expect(translate("km", "It should finish soonest of the 12 suitable machines available right now.")).toContain("១២");
  });

  it("leaves unknown sentences in English", () => {
    expect(translate("km", "Something nobody wrote down.")).toBe("Something nobody wrote down.");
  });
});
