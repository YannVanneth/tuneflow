import { act, render, renderHook, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ProgressPanel } from "@/components/builds/progress-panel";
import { BUILD_POLL_MS, useBuild } from "@/components/builds/use-build";
import type { BuildOut } from "@/lib/builds-types";
import { BUILD_DRAFT, BUILD_GENERATING, BUILD_REVIEWING } from "../fixtures/builds";

const json = (body: unknown) => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });

describe("builds progress", () => {
  it("shows how many examples are written and what they cost so far", () => {
    render(<ProgressPanel build={BUILD_GENERATING} onRetry={() => {}} />);
    expect(screen.getByTestId("build-progress")).toHaveTextContent("Writing examples… 252 of 600 · $0.14 so far");
  });

  it("when done, links to checking the examples", () => {
    render(<ProgressPanel build={BUILD_REVIEWING} onRetry={() => {}} />);
    expect(screen.getByText("588 examples are ready to check")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Check your examples/ })).toHaveAttribute("href", `/data/${BUILD_REVIEWING.id}/review`);
  });

  it("a failed build shows its plain error and Try again", () => {
    const onRetry = vi.fn();
    const failed: BuildOut = { ...BUILD_GENERATING, status: "failed", error: "The AI provider is busy right now. Try again in a few minutes.", error_detail: null };
    render(<ProgressPanel build={failed} onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("The AI provider is busy right now.");
    screen.getByRole("button", { name: "Try again" }).click();
    expect(onRetry).toHaveBeenCalledOnce();
    expect(screen.queryByRole("button", { name: "Show technical details" })).toBeNull();
  });
});

describe("build polling", () => {
  let current: BuildOut;
  let fetchMock: ReturnType<typeof vi.fn>;
  beforeEach(() => {
    vi.useFakeTimers();
    fetchMock = vi.fn(async () => json(current));
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });
  const flush = () => act(async () => { await vi.advanceTimersByTimeAsync(0); });

  it("polls every 2 s while a file is being read, and stops when all are done", async () => {
    current = BUILD_DRAFT; // one source still extracting
    const { result } = renderHook(() => useBuild(BUILD_DRAFT.id));
    await flush();
    expect(result.current.build?.id).toBe(BUILD_DRAFT.id);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(BUILD_POLL_MS); });
    expect(fetchMock).toHaveBeenCalledTimes(2);

    current = { ...BUILD_DRAFT, sources: BUILD_DRAFT.sources.map((s) => (s.status === "extracting" ? { ...s, status: "ready" } : s)) };
    await act(async () => { await vi.advanceTimersByTimeAsync(BUILD_POLL_MS); });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    await act(async () => { await vi.advanceTimersByTimeAsync(BUILD_POLL_MS * 5); });
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("polls while examples are being written and stops when they are ready", async () => {
    current = BUILD_GENERATING;
    const { result } = renderHook(() => useBuild(BUILD_GENERATING.id));
    await flush();
    current = BUILD_REVIEWING;
    await act(async () => { await vi.advanceTimersByTimeAsync(BUILD_POLL_MS); });
    expect(result.current.build?.status).toBe("reviewing");
    await act(async () => { await vi.advanceTimersByTimeAsync(BUILD_POLL_MS * 5); });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("set() with a fresh build restarts polling", async () => {
    current = BUILD_REVIEWING;
    const { result } = renderHook(() => useBuild(BUILD_REVIEWING.id));
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    current = BUILD_GENERATING;
    act(() => result.current.set(BUILD_GENERATING));
    await act(async () => { await vi.advanceTimersByTimeAsync(BUILD_POLL_MS); });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
