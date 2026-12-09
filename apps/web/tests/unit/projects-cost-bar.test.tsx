import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CostBar } from "@/components/projects/cost-bar";
import { I18nProvider } from "@/lib/i18n";
import { CHECK_OK, CHECK_PROBLEMS } from "../fixtures/workflows";

const base = { checking: false, error: null, onRetry: () => {}, onStart: () => {}, onShowProblem: () => {} };

describe("projects cost bar", () => {
  it("cost bar shows dollars time and budget", () => {
    render(<CostBar {...base} check={CHECK_OK} />);
    const bar = screen.getByTestId("cost-bar");
    expect(bar).toHaveTextContent("about $0.80 · 45 min · $18.20 left");
    // The plain reasons sit behind the price.
    expect(screen.queryByText(/Using the Small & cheap brain/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /about \$0\.80/ }));
    const details = screen.getByRole("dialog", { name: "Price details" });
    expect(details).toHaveTextContent("Using the Small & cheap brain because you have 588 examples");
    expect(details).toHaveTextContent("Using an RTX 4090 at $0.35 an hour");
    expect(details).toHaveTextContent("at most $1.10");
    expect(document.body).not.toHaveTextContent(/[ក-៿]/);
  });

  it("details list what Autopilot stepped down", () => {
    const stepped = { ...CHECK_OK, decision: { ...CHECK_OK.decision!, stepped_down: ["Picked a smaller brain to fit your $5.00 budget."] } };
    render(<CostBar {...base} check={stepped} />);
    fireEvent.click(screen.getByRole("button", { name: /about \$0\.80/ }));
    expect(screen.getByRole("dialog", { name: "Price details" })).toHaveTextContent("Picked a smaller brain to fit your $5.00 budget.");
  });

  it("start button shows at-most price and is disabled with problems", () => {
    const onStart = vi.fn();
    const { rerender } = render(<CostBar {...base} onStart={onStart} check={CHECK_OK} />);
    const start = screen.getByRole("button", { name: "Start training (at most $1.10)" });
    expect(start).toBeEnabled();
    fireEvent.click(start);
    expect(onStart).toHaveBeenCalledOnce();

    const onShowProblem = vi.fn();
    rerender(<CostBar {...base} onShowProblem={onShowProblem} check={CHECK_PROBLEMS} />);
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Fix 3 things before starting" }));
    expect(onShowProblem).toHaveBeenCalledWith(CHECK_PROBLEMS.problems[0]);

    // can_start false with no problems listed still keeps Start off.
    rerender(<CostBar {...base} check={{ ...CHECK_OK, can_start: false }} />);
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();
  });

  it("while checking it says so calmly and Start waits", () => {
    render(<CostBar {...base} checking check={CHECK_OK} />);
    expect(screen.getByTestId("cost-bar")).toHaveTextContent("Working out the price…");
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();
  });

  it("a failed check shows retry", () => {
    const onRetry = vi.fn();
    render(<CostBar {...base} onRetry={onRetry} error="Can't reach the server." check={null} />);
    expect(screen.getByTestId("cost-bar")).toHaveTextContent("Couldn't check the price right now");
    expect(screen.getByRole("button", { name: /Start training/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("Khmer numerals in Khmer mode", () => {
    render(<I18nProvider lang="km"><CostBar {...base} check={CHECK_OK} /></I18nProvider>);
    expect(screen.getByTestId("cost-bar")).toHaveTextContent("$០.៨០");
    expect(screen.getByTestId("cost-bar")).toHaveTextContent("៤៥");
  });
});
