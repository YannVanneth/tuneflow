import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CostBar } from "@/components/new-run/cost-bar";
import { formatDuration, formatUsd, startBlocker } from "@/components/new-run/cost";
import { I18nProvider } from "@/lib/i18n";
import { ESTIMATE } from "../fixtures/runs";

const ready = { estimate: ESTIMATE, estimating: false, error: null, maxSpend: 5, fileReady: true };

describe("new-run cost bar", () => {
  it("cost bar shows dollars and remaining budget", () => {
    const onStart = vi.fn();
    render(<CostBar {...ready} onStart={onStart} />);
    expect(screen.getByTestId("cost-bar")).toHaveTextContent("Estimated $0.32");
    expect(screen.getByTestId("cost-bar")).toHaveTextContent("about 45 min");
    expect(screen.getByTestId("cost-bar")).toHaveTextContent("Your remaining budget $18.20");
    // The plain reasons wait behind technical details, so the bar stays short.
    expect(screen.queryByText(/cheapest machine with enough memory/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show technical details" }));
    expect(screen.getByText(/cheapest machine with enough memory/)).toBeInTheDocument();
    const start = screen.getByRole("button", { name: "Start training ($0.32)" });
    expect(start).toBeEnabled();
    fireEvent.click(start);
    expect(onStart).toHaveBeenCalledOnce();
  });

  it("over budget shows plain warning and disables start", () => {
    render(<CostBar {...ready} estimate={{ ...ESTIMATE, fits_monthly_budget: false, remaining_budget_usd: 0.2 }} onStart={() => {}} />);
    expect(screen.getByRole("alert")).toHaveTextContent("more than the $0.20 left in your monthly budget");
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();
  });

  it("a limit below the worst case shows a warning and disables start", () => {
    render(<CostBar {...ready} maxSpend={0.4} onStart={() => {}} />);
    expect(screen.getByRole("alert")).toHaveTextContent("more than your $0.40 limit");
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();
  });

  it("a limit below the worst case suggests one with room for saving, rounded up to 50 cents", () => {
    // usd_high 0.55 x 1.25 = 0.6875 -> $1.00
    render(<CostBar {...ready} maxSpend={0.4} onStart={() => {}} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Set the limit to $1.00 or more");
    expect(alert).toHaveTextContent("The limit should leave room for saving your AI at the end.");
    expect(alert).not.toHaveTextContent("Raise the limit");
    // 2.10 x 1.25 = 2.625 -> $3.00; 2.00 x 1.25 = 2.50 stays $2.50
    expect(startBlocker({ ...ready, maxSpend: 1, estimate: { ...ESTIMATE, usd_high: 2.1 } })!.message).toContain("$3.00 or more");
    expect(startBlocker({ ...ready, maxSpend: 1, estimate: { ...ESTIMATE, usd_high: 2 } })!.message).toContain("$2.50 or more");
  });

  it("over the team limit shows a warning and disables start", () => {
    render(<CostBar {...ready} estimate={{ ...ESTIMATE, fits_run_cap: false }} onStart={() => {}} />);
    expect(screen.getByRole("alert")).toHaveTextContent("more than your team allows for one training");
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();
  });

  it("shows no Khmer in English and Khmer numerals in Khmer", () => {
    const { unmount } = render(<CostBar {...ready} onStart={() => {}} />);
    expect(document.body.textContent).not.toMatch(/[ក-៿]/);
    unmount();
    render(<I18nProvider lang="km"><CostBar {...ready} onStart={() => {}} /></I18nProvider>);
    expect(screen.getByTestId("cost-bar")).toHaveTextContent("$០.៣២");
  });
});

describe("new-run cost helpers", () => {
  it("money shows two decimals", () => {
    expect(formatUsd(0.3)).toBe("$0.30");
    expect(formatUsd(18.2)).toBe("$18.20");
  });

  it("time reads in plain words", () => {
    const t = (s: string, v?: Record<string, unknown>) => s.replace(/\{(\w+)\}/g, (_, k) => String(v?.[k]));
    expect(formatDuration(0.75, t)).toBe("about 45 min");
    expect(formatDuration(0.05, t)).toBe("about 5 min");
    expect(formatDuration(1.5, t)).toBe("about 1 hr 30 min");
    expect(formatDuration(2, t)).toBe("about 2 hr");
  });

  it("start waits for the file first", () => {
    expect(startBlocker({ ...ready, fileReady: false, estimate: null })?.kind).toBe("wait");
    expect(startBlocker(ready)).toBeNull();
  });
});
