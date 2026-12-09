import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/components/kit";
import { PlaygroundView } from "@/components/playground/chat-view";
import type { PlaygroundStatus } from "@/components/playground/types";
import { I18nProvider } from "@/lib/i18n";

const BASE_STATUS: PlaygroundStatus = {
  run_id: "run_1",
  run_name: "Support bot v1",
  model_id: "llama-3.2-3b",
  model_label: "Small & cheap",
  run_ready: true,
  cpu: {
    available: true,
    busy: false,
    reason: null,
    max_model_size_b: 4.0,
    idle_minutes: 10,
  },
  gpu: {
    available: true,
    can_start: true,
    reason: null,
    price_usd: 0.1,
    dph_usd: 0.4,
    gpu_name: "RTX 4090",
    max_minutes: 15,
    available_budget_usd: 15.0,
    over_budget: false,
  },
  session: null,
};

function mockFetch(handlers: Record<string, (init?: RequestInit) => Response>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    const key = `${method} ${url}`;
    const handler = handlers[key];
    if (!handler) throw new Error(`Unexpected fetch: ${key}`);
    return handler(init);
  });
}

function renderPlayground(id = "run_1", lang: "en" | "km" = "en") {
  return render(
    <I18nProvider lang={lang}>
      <ToastProvider>
        <PlaygroundView id={id} />
      </ToastProvider>
    </I18nProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("PlaygroundView", () => {
  it("shows both free CPU chat and paid GPU fast chat with price in dollars", async () => {
    mockFetch({
      "GET /api/runs/run_1/playground": () =>
        new Response(JSON.stringify(BASE_STATUS), { status: 200 }),
    });

    renderPlayground();

    expect(await screen.findByRole("heading", { level: 1, name: "Chat with your AI" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start free chat" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start fast chat ($0.10)" })).toBeInTheDocument();
    // English mode must show no Khmer characters.
    expect(document.body.textContent).not.toMatch(/[ក-៿]/);
  });

  it("shows only Fast chat (GPU) with a plain reason when the model is too large for CPU", async () => {
    const bigStatus: PlaygroundStatus = {
      ...BASE_STATUS,
      model_id: "qwen-2.5-7b",
      model_label: "Balanced",
      cpu: {
        available: false,
        busy: false,
        reason: "This AI is too large for free CPU chat. Use Fast chat (GPU) instead.",
        max_model_size_b: 4.0,
        idle_minutes: 10,
      },
    };
    mockFetch({
      "GET /api/runs/run_1/playground": () =>
        new Response(JSON.stringify(bigStatus), { status: 200 }),
    });

    renderPlayground();

    expect(
      await screen.findByText("This AI is too large for free CPU chat. Use Fast chat (GPU) instead."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Start free chat" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start fast chat ($0.10)" })).toBeInTheDocument();
  });

  it("shows busy message when someone else is using free CPU chat", async () => {
    const busyStatus: PlaygroundStatus = {
      ...BASE_STATUS,
      cpu: { ...BASE_STATUS.cpu, busy: true },
    };
    mockFetch({
      "GET /api/runs/run_1/playground": () =>
        new Response(JSON.stringify(busyStatus), { status: 200 }),
    });

    renderPlayground();

    expect(await screen.findByText("Someone else is chatting, wait a moment.")).toBeInTheDocument();
  });

  it("shows starting status, countdown, and live cost for a GPU session", async () => {
    const startingGpu: PlaygroundStatus = {
      ...BASE_STATUS,
      session: {
        id: "pg_123",
        run_id: "run_1",
        mode: "gpu",
        status: "starting",
        gpu_name: "RTX 4090",
        dph_usd: 0.4,
        max_cost_usd: 0.1,
        spent_usd: 0.02,
        seconds_left: 840,
        error: null,
      },
    };
    mockFetch({
      "GET /api/runs/run_1/playground": () =>
        new Response(JSON.stringify(startingGpu), { status: 200 }),
    });

    renderPlayground();

    expect(await screen.findByText("Getting your AI ready… about 1 minute")).toBeInTheDocument();
    expect(screen.getByText(/14:00/)).toBeInTheDocument();
    expect(screen.getByText(/\$0\.02/)).toBeInTheDocument();
  });

  it("streams chat replies, clears chat, and stops the session", async () => {
    const readyCpu: PlaygroundStatus = {
      ...BASE_STATUS,
      session: {
        id: "pg_cpu1",
        run_id: "run_1",
        mode: "cpu",
        status: "ready",
        gpu_name: null,
        dph_usd: 0,
        max_cost_usd: 0,
        spent_usd: 0,
        seconds_left: null,
        error: null,
      },
    };

    const sseBody =
      'data: {"delta":"Hello "}\n\n' +
      'data: {"delta":"from your AI!"}\n\n' +
      'data: {"done":true}\n\n';

    mockFetch({
      "GET /api/runs/run_1/playground": () =>
        new Response(JSON.stringify(readyCpu), { status: 200 }),
      "POST /api/runs/run_1/playground/chat": () =>
        new Response(sseBody, {
          status: 200,
          headers: { "content-type": "text/event-stream" },
        }),
      "POST /api/runs/run_1/playground/stop": () =>
        new Response(JSON.stringify(BASE_STATUS), { status: 200 }),
    });

    renderPlayground();

    const input = await screen.findByPlaceholderText("Ask your AI something…");
    fireEvent.change(input, { target: { value: "Hi there" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(await screen.findByText("Hello from your AI!")).toBeInTheDocument();
    expect(screen.getByText("Hi there")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Clear chat" }));
    expect(screen.queryByText("Hello from your AI!")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Stop chat" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Start free chat" })).toBeInTheDocument();
    });
  });

  it("translates the playground page in Khmer mode", async () => {
    mockFetch({
      "GET /api/runs/run_1/playground": () =>
        new Response(JSON.stringify(BASE_STATUS), { status: 200 }),
    });

    renderPlayground("run_1", "km");

    await waitFor(() => {
      expect(document.body.textContent).toMatch(/[ក-៿]/);
    });
    expect(screen.queryByText("Chat with your AI")).not.toBeInTheDocument();
    expect(screen.queryByText("Start free chat")).not.toBeInTheDocument();
  });
});
