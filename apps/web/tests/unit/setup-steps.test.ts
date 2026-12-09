import { describe, expect, it } from "vitest";
import { STEPS } from "@/app/setup/steps";

const optional = (id: string) => STEPS.find((s) => s.id === id)?.optional === true;

describe("setup steps", () => {
  it("Vast.ai and the AI provider can be skipped and connected later", () => {
    expect(optional("vast")).toBe(true);
    expect(optional("llm")).toBe(true);
  });

  it("the admin account, public address and team defaults cannot be skipped", () => {
    for (const id of ["admin", "public_url", "defaults"]) expect(optional(id)).toBe(false);
  });
});
