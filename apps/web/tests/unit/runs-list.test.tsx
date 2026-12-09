import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RUN_LIST } from "../fixtures/runs";

vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));
import Runs from "@/app/(app)/runs/page";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("runs list refresh", () => {
  let down = false;
  let calls = 0;
  beforeEach(() => {
    vi.useFakeTimers();
    down = false;
    calls = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url === "/api/runs/limits") return json({ run_max_spend_usd: 5, remaining_budget_usd: 20, demo_gpu: false });
      calls++;
      return down ? json({ detail: "x" }, 502) : json(RUN_LIST);
    }));
  });
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });
  const wait = (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

  it("keeps retrying with backoff after a failed refresh, says it is reconnecting, then recovers", async () => {
    render(<Runs />);
    await wait(0);
    expect(screen.getByText("Support bot v1")).toBeInTheDocument();
    expect(calls).toBe(1);

    down = true;
    await wait(5000);                       // refresh fails
    expect(calls).toBe(2);
    expect(screen.getByRole("status")).toHaveTextContent("Reconnecting…");
    expect(screen.getByText("Support bot v1")).toBeInTheDocument();
    await wait(10_000);                     // first retry (5 s x 2), still failing
    expect(calls).toBe(3);
    await wait(20_000);                     // second retry backs off further
    expect(calls).toBe(4);

    down = false;
    await wait(40_000);
    expect(calls).toBe(5);
    expect(screen.queryByText("Reconnecting…")).toBeNull();
    await wait(5000);                       // back to the normal pace
    expect(calls).toBe(6);
  });
});
