import { describe, expect, it } from "vitest";
import { parseDollars } from "@/lib/money";
import { messageOf } from "@/lib/api";

describe("parseDollars", () => {
  it("accepts plain amounts", () => {
    expect(parseDollars("20")).toEqual({ ok: true, value: 20 });
    expect(parseDollars(" 0.5 ")).toEqual({ ok: true, value: 0.5 });
  });
  it("treats blank as empty, not $0", () => {
    expect(parseDollars("")).toEqual({ ok: true, value: null });
  });
  it("rejects negative, non-finite and non-numeric input", () => {
    for (const s of ["-1", "1e999", "Infinity", "abc", "NaN"]) expect(parseDollars(s).ok).toBe(false);
  });
});

describe("messageOf", () => {
  it("never shows raw validation lists", () => {
    const raw = [{ loc: ["body", "password"], msg: "String should have at least 8 characters", type: "x" }];
    expect(messageOf(raw, 422)).not.toContain("String should");
  });
  it("passes plain sentences through", () => {
    expect(messageOf("Use a password with at least 8 characters.", 422)).toBe("Use a password with at least 8 characters.");
  });
  it("never shows a bare status code", () => {
    expect(messageOf(undefined, 404)).not.toMatch(/\d{3}/);
  });
});
