import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { PricePanel } from "@/components/builds/price-panel";
import { minutesInWords } from "@/components/builds/format";
import { I18nProvider } from "@/lib/i18n";
import { ESTIMATE } from "../fixtures/builds";

const base = { estimate: ESTIMATE, estimating: false, error: null, target: null, onTarget: () => {}, onMake: () => {} };

describe("builds price panel", () => {
  it("price shows dollars and budget", () => {
    const onMake = vi.fn();
    render(<PricePanel {...base} onMake={onMake} />);
    const panel = screen.getByTestId("build-price");
    expect(panel).toHaveTextContent("We'll create about 600 examples from 42 pages");
    expect(panel).toHaveTextContent("about $0.35");
    expect(panel).toHaveTextContent("about 6 minutes");
    expect(panel).toHaveTextContent("Your remaining budget $18.20");
    // The plain reasons show as chips.
    expect(screen.getByText("About 10 examples from each part of your files.")).toBeInTheDocument();
    // The model name is a technical detail: hidden until asked for.
    expect(panel).not.toHaveTextContent("claude-haiku-5-5");
    fireEvent.click(screen.getByRole("button", { name: "Show technical details" }));
    expect(panel).toHaveTextContent("claude-haiku-5-5");
    expect(panel).toHaveTextContent("$0.50");
    const make = screen.getByRole("button", { name: "Make examples ($0.35)" });
    expect(make).toBeEnabled();
    fireEvent.click(make);
    expect(onMake).toHaveBeenCalledOnce();
    expect(document.body.textContent).not.toMatch(/[ក-៿]/);
  });

  it("the slider changes how many examples, from 50 to 2000", () => {
    const onTarget = vi.fn();
    render(<PricePanel {...base} onTarget={onTarget} />);
    const slider = screen.getByRole("slider", { name: "How many examples" });
    expect(slider).toHaveAttribute("min", "50");
    expect(slider).toHaveAttribute("max", "2000");
    expect(slider).toHaveValue("600");
    fireEvent.change(slider, { target: { value: "1200" } });
    expect(onTarget).toHaveBeenCalledWith(1200);
  });

  it("over the monthly budget shows a plain warning and blocks making examples", () => {
    render(<PricePanel {...base} estimate={{ ...ESTIMATE, fits_monthly_budget: false, remaining_budget_usd: 0.2 }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("more than the $0.20 left in your monthly budget");
    expect(screen.getByRole("button", { name: /Make examples/ })).toBeDisabled();
  });

  it("an estimate error is shown in plain words and blocks making examples", () => {
    render(<PricePanel {...base} estimate={null} error="Add at least one file to see the price." />);
    expect(screen.getByRole("alert")).toHaveTextContent("Add at least one file to see the price.");
    expect(screen.getByRole("button", { name: /Make examples/ })).toBeDisabled();
  });

  it("Khmer mode shows Khmer numerals in dollars", () => {
    render(<I18nProvider lang="km"><PricePanel {...base} /></I18nProvider>);
    expect(screen.getByTestId("build-price")).toHaveTextContent("$០.៣៥");
  });

  it("minutes read as plain time", () => {
    expect(minutesInWords(0.4)).toBe("less than a minute");
    expect(minutesInWords(1)).toBe("about 1 minute");
    expect(minutesInWords(6.2)).toBe("about 6 minutes");
    expect(minutesInWords(90)).toBe("about 1.5 hours");
  });
});
