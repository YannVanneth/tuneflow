import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { POLL_MS, useRun } from "@/components/runs/use-run";
import type { RunDetail } from "@/lib/runs-types";
import { EVENTS, RUN_READY, RUN_TRAINING } from "../fixtures/runs";

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });

describe("run polling", () => {
  let detail: RunDetail;
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.useFakeTimers();
    detail = RUN_TRAINING;
    fetchMock = vi.fn(async (url: string) => {
      if (url.includes("/events")) {
        const after = Number(new URL(url, "http://x").searchParams.get("after"));
        return json(EVENTS.filter((e) => e.seq > after));
      }
      return json(detail);
    });
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

  const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });
  const detailCalls = () => fetchMock.mock.calls.filter(([u]) => !String(u).includes("/events")).length;

  it("polls every 3 s while active, asks only for new events, and stops when final", async () => {
    const { result } = renderHook(() => useRun(RUN_TRAINING.id));
    await flush();
    expect(result.current.run?.status).toBe("training");
    expect(result.current.events).toHaveLength(EVENTS.length);
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/events?after=-1"), expect.anything());

    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS); });
    expect(detailCalls()).toBe(2);
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining(`/events?after=${EVENTS.at(-1)!.seq}`), expect.anything());
    expect(result.current.events).toHaveLength(EVENTS.length);

    detail = RUN_READY;
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS); });
    expect(result.current.run?.status).toBe("ready");
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS * 5); });
    expect(detailCalls()).toBe(3);
  });

  it("a final answer from Stop ends polling at once", async () => {
    const { result } = renderHook(() => useRun(RUN_TRAINING.id));
    await flush();
    act(() => result.current.replace({ ...RUN_TRAINING, status: "cancelled", can_cancel: false }));
    await act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS * 3); });
    expect(result.current.run?.status).toBe("cancelled");
    expect(detailCalls()).toBe(1);
  });

  it("a run that already ended loads every event page, so the last log lines show", async () => {
    detail = RUN_READY;
    const many = Array.from({ length: 450 }, (_, i) => ({ seq: i, ts: "2026-12-10T08:00:00Z", kind: "log" as const, data: { level: "info", line: `line ${i}` } }));
    fetchMock.mockImplementation(async (url: string) => {
      if (url.includes("/events")) {
        const q = new URL(url, "http://x").searchParams;
        const after = Number(q.get("after")), limit = Number(q.get("limit"));
        return json(many.filter((e) => e.seq > after).slice(0, limit));
      }
      return json(detail);
    });
    const { result } = renderHook(() => useRun(RUN_READY.id));
    await flush();
    await flush();
    expect(result.current.events.at(-1)?.seq).toBe(449);
    expect(fetchMock.mock.calls.filter(([u]) => String(u).includes("/events")).length).toBe(3);
  });
});
