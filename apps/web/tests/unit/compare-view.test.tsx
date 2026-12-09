import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CompareView } from "@/components/compare/compare-view";
import type { CompareResponse } from "@/components/compare/types";
import { ToastProvider } from "@/components/kit";
import { I18nProvider } from "@/lib/i18n";

const LONG_ANSWER = "This is a detailed answer about our return policy. ".repeat(12).trim();

const SAMPLE_COMPARE: CompareResponse = {
  run_id: "run_1",
  run_name: "Support bot v1",
  can_vote: true,
  rows: [
    {
      idx: 0,
      question: "How do I reset my password?",
      before: "Click forgot password.",
      after: "Open Settings, choose Reset password, and check your email within 2 minutes.",
      vote: "after",
    },
    {
      idx: 1,
      question: "What is your return policy?",
      before: LONG_ANSWER,
      after: "You can return items within 30 days with your receipt.",
      vote: null,
    },
  ],
  summary: { total: 2, voted: 1, after: 1, before: 0, same: 0 },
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

function renderCompare(id = "run_1", lang: "en" | "km" = "en") {
  return render(
    <I18nProvider lang={lang}>
      <ToastProvider>
        <CompareView id={id} />
      </ToastProvider>
    </I18nProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("CompareView", () => {
  it("renders summary, side-by-side answers, collapses long answers, and saves votes", async () => {
    const voteBodies: unknown[] = [];
    mockFetch({
      "GET /api/runs/run_1/compare": () =>
        new Response(JSON.stringify(SAMPLE_COMPARE), { status: 200 }),
      "PUT /api/runs/run_1/compare/1/vote": (init) => {
        voteBodies.push(JSON.parse(String(init?.body)));
        return new Response(
          JSON.stringify({
            idx: 1,
            vote: "after",
            summary: { total: 2, voted: 2, after: 2, before: 0, same: 0 },
          }),
          { status: 200 },
        );
      },
    });

    renderCompare();

    expect(await screen.findByText("After training was better on 1 of 2 questions")).toBeInTheDocument();
    expect(screen.getAllByText("Before training")).toHaveLength(2);
    expect(screen.getAllByText("After training")).toHaveLength(2);
    expect(screen.getByText("How do I reset my password?")).toBeInTheDocument();

    // Long answer is collapsed with "Show all" and expands on click.
    const cards = screen.getAllByRole("article");
    const secondCard = cards[1];
    expect(within(secondCard).queryByText(LONG_ANSWER)).not.toBeInTheDocument();
    fireEvent.click(within(secondCard).getByRole("button", { name: "Show all" }));
    expect(within(secondCard).getByText(LONG_ANSWER)).toBeInTheDocument();
    fireEvent.click(within(secondCard).getByRole("button", { name: "Show less" }));
    expect(within(secondCard).queryByText(LONG_ANSWER)).not.toBeInTheDocument();

    // Voting saves immediately and updates the summary.
    const afterBtn = within(secondCard).getByRole("button", { name: "After" });
    expect(afterBtn).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(afterBtn);

    await waitFor(() => {
      expect(screen.getByText("After training was better on 2 of 2 questions")).toBeInTheDocument();
    });
    expect(voteBodies).toEqual([{ vote: "after" }]);
    expect(within(secondCard).getByRole("button", { name: "After" })).toHaveAttribute("aria-pressed", "true");

    // No Khmer text leaks into English mode.
    expect(document.body.textContent).not.toMatch(/[ក-៿]/);
  });

  it("shows an empty state when the run has no compare answers", async () => {
    mockFetch({
      "GET /api/runs/run_empty/compare": () =>
        new Response(
          JSON.stringify({
            run_id: "run_empty",
            run_name: "Quick test",
            can_vote: true,
            rows: [],
            summary: { total: 0, voted: 0, after: 0, before: 0, same: 0 },
          }),
          { status: 200 },
        ),
    });

    renderCompare("run_empty");

    expect(await screen.findByText("No comparison answers yet")).toBeInTheDocument();
    expect(screen.queryByText(/After training was better/)).not.toBeInTheDocument();
  });

  it("translates the compare page in Khmer mode", async () => {
    mockFetch({
      "GET /api/runs/run_1/compare": () =>
        new Response(JSON.stringify(SAMPLE_COMPARE), { status: 200 }),
    });

    renderCompare("run_1", "km");

    await waitFor(() => {
      expect(document.body.textContent).toMatch(/[ក-៿]/);
    });
    expect(screen.queryByText("Before training")).not.toBeInTheDocument();
    expect(screen.queryByText("After training")).not.toBeInTheDocument();
    expect(screen.queryByText("Which is better?")).not.toBeInTheDocument();
  });
});
